# services/jira.py
from __future__ import annotations

import json
import logging
import re
import subprocess
from dataclasses import dataclass, field

from services.jira_attachments import (
    Attachment,
    SkippedAttachment,
    download_attachment,
    filter_attachments,
)

logger = logging.getLogger(__name__)

TICKET_KEY_PATTERN = r"[A-Z][A-Z0-9]+-\d+"
JIRA_URL_PATTERN = re.compile(
    rf"https?://[a-zA-Z0-9.-]+\.atlassian\.net/browse/({TICKET_KEY_PATTERN})"
)

SENTRY_LINK_PATTERN = re.compile(
    r"\[([A-Z0-9-]+?)-[A-Z0-9]+\]"
    r"\((https?://[^\s)]+/issues/(\d+)/[^\s)]*)\)"
)

BACKEND_PATTERN = re.compile(r"\(back-?end\)", re.IGNORECASE)
FRONTEND_PATTERN = re.compile(r"\(front-?end\)", re.IGNORECASE)

TITLE_CLEANUP_PATTERN = re.compile(r"\((?:back|front)-?end\)", re.IGNORECASE)


def parse_ticket_key(text: str) -> str | None:
    """Extract Jira ticket key (e.g. 'PROJ-123') from a URL string using regex."""
    match = JIRA_URL_PATTERN.search(text)
    return match.group(1) if match else None


def parse_sentry_info(description: str) -> dict | None:
    """Find Sentry issue link in ticket description, return dict with project_name, url, and issue_id."""
    match = SENTRY_LINK_PATTERN.search(description)
    if not match:
        return None
    return {
        "project_name": match.group(1),
        "url": match.group(2),
        "issue_id": match.group(3),
    }


def is_backend_ticket(summary: str) -> bool:
    """Check if ticket summary contains the '(Back-End)' marker (case-insensitive)."""
    return bool(BACKEND_PATTERN.search(summary))


def parse_fix_version(fix_versions: list | None) -> str | None:
    """Get the version name from the first item in Jira's fixVersions array."""
    if not fix_versions:
        return None
    return fix_versions[0].get("name")


def generate_branch_name(ticket_key: str, summary: str, max_length: int = 80) -> str:
    """Create a git branch name from ticket key and summary slug (e.g. 'PROJ-123-fix-login-bug')."""
    cleaned = TITLE_CLEANUP_PATTERN.sub("", summary).strip()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", cleaned).strip("-").lower()
    branch = f"{ticket_key}-{slug}"
    if len(branch) > max_length:
        branch = branch[:max_length].rstrip("-")
    return branch


@dataclass
class JiraTicket:
    """Data container for parsed Jira ticket info (similar to a TypeScript interface)."""
    key: str
    summary: str
    description: str
    fix_version: str | None
    sentry_info: dict | None
    is_backend: bool
    comments: str
    attachments: list[Attachment] = field(default_factory=list)
    skipped_attachments: list[SkippedAttachment] = field(default_factory=list)


def _run_jira_view(ticket_key: str) -> dict:
    """Run `jira issue view KEY --raw` and return the parsed issue JSON."""
    try:
        proc = subprocess.run(
            ["jira", "issue", "view", ticket_key, "--raw", "--comments", "10"],
            capture_output=True, text=True, timeout=30.0,
        )
    except FileNotFoundError:
        raise RuntimeError("jira CLI is required but not found on PATH; see README setup")
    if proc.returncode != 0:
        raise RuntimeError(f"jira issue view failed (exit {proc.returncode}): {proc.stderr[:500]}")
    return json.loads(proc.stdout)


def fetch_ticket(
    ticket_key: str,
    attachments_dir: str | None = None,
    jira_email: str | None = None,
    jira_api_token: str | None = None,
) -> JiraTicket:
    """Fetch a Jira ticket via the jira CLI; optionally download filtered attachments."""
    data = _run_jira_view(ticket_key)
    fields = data["fields"]
    summary = fields.get("summary", "")
    description = _adf_to_text(fields.get("description"))
    fix_versions = fields.get("fixVersions", [])
    comments = _format_comments(fields.get("comment", {}))

    attachments: list[Attachment] = []
    skipped: list[SkippedAttachment] = []
    if attachments_dir and jira_email and jira_api_token:
        raw_attachments = fields.get("attachment", []) or []
        to_download, skipped = filter_attachments(raw_attachments)
        for meta in to_download:
            att = download_attachment(meta, attachments_dir, jira_email, jira_api_token)
            if att is not None:
                attachments.append(att)
            else:
                skipped.append(SkippedAttachment(meta.get("filename", "?"), "download failed"))

    return JiraTicket(
        key=ticket_key,
        summary=summary,
        description=description,
        fix_version=parse_fix_version(fix_versions),
        sentry_info=parse_sentry_info(description),
        is_backend=is_backend_ticket(summary),
        comments=comments,
        attachments=attachments,
        skipped_attachments=skipped,
    )



def _format_comments(comment_field: dict | None) -> str:
    """Extract and format Jira comments from the comment field response."""
    if not comment_field:
        return ""
    raw_comments = comment_field.get("comments", [])
    if not raw_comments:
        return ""

    parts: list[str] = []
    for c in raw_comments:
        author = c.get("author", {}).get("displayName", "Unknown")
        created = c.get("created", "")[:10]
        body = _adf_to_text(c.get("body"))
        if body.strip():
            parts.append(f"**{author}** ({created}):\n{body.strip()}")
    return "\n\n---\n\n".join(parts)


def _adf_to_text(adf: dict | None) -> str:
    """Extract plain text from Atlassian Document Format."""
    if adf is None:
        return ""
    if isinstance(adf, str):
        return adf

    block_types = {"paragraph", "heading", "blockquote", "codeBlock", "rule"}
    line_types = {"listItem", "tableRow", "decisionItem", "taskItem"}

    parts: list[str] = []

    def _walk(node: dict | list) -> None:
        if isinstance(node, dict):
            node_type = node.get("type")
            if node_type == "text":
                text = node.get("text", "")
                link_href = None
                for mark in node.get("marks", []):
                    if mark.get("type") == "link":
                        link_href = mark["attrs"]["href"]
                if link_href:
                    parts.append(f"[{text}]({link_href})")
                else:
                    parts.append(text)
            elif node_type == "hardBreak":
                parts.append("\n")
            for child in node.get("content", []):
                _walk(child)
            if node_type in block_types:
                parts.append("\n\n")
            elif node_type in line_types:
                parts.append("\n")
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(adf)
    return "".join(parts).strip()
