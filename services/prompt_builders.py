# services/prompt_builders.py
from __future__ import annotations

import json

import prompts


def build_diagnosis_prompt(
    error_title: str, sentry_context: str, jira_description: str, repo_name: str,
    docs_path: str | None = None, jira_comments: str = "",
    attachment_paths: list[str] | None = None,
) -> str:
    """Build the diagnosis prompt by filling template variables with error details."""
    docs_phase = ""
    if docs_path:
        docs_phase = prompts.load("docs_phase", docs_path=docs_path)

    if not sentry_context:
        sentry_context = (
            "No Sentry data available for this ticket. "
            "Diagnose from the Jira description and codebase only. "
            "Be explicit about what is confirmed vs assumed — "
            "without error context, your diagnosis is based on code reading alone."
        )

    attachments_section = ""
    if attachment_paths:
        lines = "\n".join(f"- {p}" for p in attachment_paths)
        attachments_section = (
            "## Ticket attachments\n"
            "Files attached to the Jira ticket, downloaded locally. Read any that look "
            "relevant before forming your diagnosis (screenshots show the bug visually; "
            "logs may contain stacktraces). Incorporate findings into your analysis. "
            "Do NOT list these files in your output report.\n\n"
            f"{lines}"
        )

    return prompts.load(
        "diagnosis",
        repo_name=repo_name,
        error_title=error_title,
        sentry_context=sentry_context,
        jira_description=jira_description,
        jira_comments=jira_comments,
        docs_phase=docs_phase,
        attachments_section=attachments_section,
    )


def build_fix_prompt(diagnosis_report: str, repo_name: str) -> str:
    """Build the fix prompt by extracting diagnosis sections and filling the fix template."""
    sections = _extract_sections(diagnosis_report)
    return prompts.load(
        "fix",
        root_cause=sections.get("Root Cause", "See diagnosis."),
        affected_files=sections.get("Affected Files", "See diagnosis."),
        similar_patterns=sections.get("Similar Patterns at Risk", "None identified."),
        proposed_fix=sections.get("Proposed Fix", diagnosis_report[:2000]),
    )


def _extract_sections(text: str) -> dict[str, str]:
    """Extract markdown ## sections from diagnosis text."""
    sections: dict[str, str] = {}
    current_name = None
    current_lines: list[str] = []

    for line in text.split("\n"):
        if line.startswith("## "):
            if current_name:
                sections[current_name] = "\n".join(current_lines).strip()
            current_name = line.lstrip("# ").strip()
            current_lines = []
        elif current_name is not None:
            current_lines.append(line)

    if current_name:
        sections[current_name] = "\n".join(current_lines).strip()

    return sections


def parse_affected_repos(
    diagnosis_text: str, primary_repo: str, repos_config: dict,
) -> list[str]:
    """Extract affected repo names from diagnosis. Falls back to [primary_repo].

    Matches against both repo directory names and Sentry project name aliases
    (e.g. NOTIFICATION-SERVICE -> notification-service -> core-api).
    """
    sections = _extract_sections(diagnosis_text)
    affected_section = sections.get("Affected Repos", "")

    no_change_markers = ["no code change", "no change needed", "no changes needed"]

    # Build alias map: all known names -> repo directory name
    available_repos = list({info["repo"] for info in repos_config.values()})
    alias_map: dict[str, str] = {}
    for repo in available_repos:
        alias_map[repo] = repo
    for sentry_key, info in repos_config.items():
        # NOTIFICATION-SERVICE -> notification-service -> core-api
        alias_map[sentry_key.lower().replace("_", "-")] = info["repo"]

    repos: list[str] = []
    for line in affected_section.split("\n"):
        lower_line = line.lower()
        if any(m in lower_line for m in no_change_markers):
            continue
        # Check aliases first (longer names first to avoid partial matches)
        for alias in sorted(alias_map, key=len, reverse=True):
            if alias in lower_line:
                repo = alias_map[alias]
                if repo not in repos:
                    repos.append(repo)
                break

    if not repos:
        return [primary_repo]

    return repos


def parse_diagnosis_output(raw_output: str) -> str:
    """Clean up Claude's diagnosis output by removing leading/trailing whitespace."""
    return raw_output.strip()


def extract_json_from_text(raw: str) -> dict:
    """Robustly extract a JSON object from Claude Code output.

    Handles: markdown code blocks, preamble text, trailing text after JSON.
    """
    text = raw.strip()

    # Strategy 1: Strip markdown code block
    if "```" in text:
        lines = text.split("\n")
        inside_block = False
        block_lines: list[str] = []
        for line in lines:
            if line.strip().startswith("```") and not inside_block:
                inside_block = True
                continue
            elif line.strip() == "```" and inside_block:
                inside_block = False
                continue
            elif inside_block:
                block_lines.append(line)
        if block_lines:
            text = "\n".join(block_lines).strip()

    # Strategy 2: Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 3: Find { ... } blocks using brace counting (try all candidates)
    search_from = 0
    while True:
        start = text.find("{", search_from)
        if start == -1:
            break
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        search_from = start + 1

    raise ValueError(f"Could not extract JSON from Claude output: {text[:200]}")
