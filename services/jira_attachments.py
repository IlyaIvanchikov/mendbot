# services/jira_attachments.py
"""Jira attachment filtering and download.

jira-cli (v1.7.0) cannot download attachments, so metadata comes from the CLI's
--raw JSON and bytes are fetched via authenticated HTTP.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

ALLOWED_EXTS = {
    # images — visual bug context
    "png", "jpg", "jpeg", "gif", "webp", "svg",
    # text / logs — stacktraces, repro details
    "txt", "log", "csv", "json", "xml", "yaml", "yml", "md", "har",
}
MAX_BYTES = 5 * 1024 * 1024  # 5 MB


@dataclass(frozen=True)
class Attachment:
    """One Jira attachment we successfully downloaded."""
    filename: str
    path: str
    size: int
    mime: str


@dataclass(frozen=True)
class SkippedAttachment:
    """One Jira attachment we deliberately didn't download."""
    filename: str
    reason: str


def _ext(filename: str) -> str:
    """Lowercase extension after the last dot, or '' if none."""
    _, _, ext = filename.rpartition(".")
    return ext.lower() if "." in filename else ""


def filter_attachments(
    raw_attachments: list[dict],
) -> tuple[list[dict], list[SkippedAttachment]]:
    """Split raw Jira attachment dicts into (to_download, skipped)."""
    kept: list[dict] = []
    skipped: list[SkippedAttachment] = []
    for meta in raw_attachments:
        filename = meta.get("filename", "")
        ext = _ext(filename)
        size = meta.get("size", 0)
        if ext not in ALLOWED_EXTS:
            skipped.append(SkippedAttachment(filename, f"type '{ext or 'none'}' not supported"))
            continue
        if size > MAX_BYTES:
            mb = size / (1024 * 1024)
            skipped.append(SkippedAttachment(filename, f"exceeds 5 MB ({mb:.1f} MB)"))
            continue
        kept.append(meta)
    return kept, skipped


def _unique_path(dest_dir: str, filename: str) -> str:
    """Return an unused path in dest_dir, suffixing -1, -2, ... on collision."""
    candidate = os.path.join(dest_dir, filename)
    if not os.path.exists(candidate):
        return candidate
    stem, dot, ext = filename.rpartition(".")
    i = 1
    while True:
        name = f"{stem}-{i}{dot}{ext}" if dot else f"{filename}-{i}"
        candidate = os.path.join(dest_dir, name)
        if not os.path.exists(candidate):
            return candidate
        i += 1


def download_attachment(
    meta: dict, dest_dir: str, jira_email: str, jira_api_token: str,
) -> Attachment | None:
    """Download one attachment via authenticated HTTP. Returns None on failure."""
    try:
        resp = httpx.get(
            meta["content"],
            auth=(jira_email, jira_api_token),
            follow_redirects=True,
            timeout=60.0,
        )
        resp.raise_for_status()
    except Exception as e:
        logger.warning(f"Attachment download failed ({meta.get('filename')}): {e}")
        return None

    dest = _unique_path(dest_dir, meta.get("filename", "attachment"))
    with open(dest, "wb") as f:
        f.write(resp.content)
    return Attachment(
        filename=meta.get("filename", os.path.basename(dest)),
        path=dest,
        size=len(resp.content),
        mime=meta.get("mimeType", ""),
    )
