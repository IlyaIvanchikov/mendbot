# slack/messages.py
from __future__ import annotations


def _risk_emoji(risk_text: str) -> str:
    """Maps risk level text ("Low"/"High"/other) to a Slack emoji."""
    lower = risk_text.lower()
    if lower.startswith("low"):
        return ":large_green_circle:"
    if lower.startswith("high"):
        return ":red_circle:"
    return ":large_yellow_circle:"


def format_short_diagnostic(
    ticket_key: str,
    repo_name: str,
    base_branch: str,
    root_cause: str,
    risk_text: str,
    affected_repos: list[str] | None = None,
) -> str:
    """Formats a compact Slack message for the diagnosis stage."""
    risk_emoji = _risk_emoji(risk_text)

    parts = [
        f":mag: *{ticket_key}* | `{repo_name}` → `{base_branch}` | {risk_emoji} {risk_text}",
    ]
    if affected_repos and len(affected_repos) > 1:
        repos_str = ", ".join(f"`{r}`" for r in affected_repos)
        parts.append(f"*Affected repos:* {repos_str}")
    parts += [
        "",
        "See the attached report for details.",
        "Reply *fix* to proceed or *skip* to pass.",
    ]
    return "\n".join(parts)


def format_pr_created(pr_url: str, branch_name: str, base_branch: str) -> str:
    """Formats a success message when the fix is applied and PR is created."""
    return (
        f":white_check_mark: Fix applied and PR created\n"
        f"*PR:* {pr_url}\n"
        f"*Branch:* `{branch_name}` → `{base_branch}`"
    )


def format_pr_created_multi(prs: list[dict]) -> str:
    """Formats a success message for multi-repo fix with multiple PRs."""
    parts = [":white_check_mark: Fix applied — PRs created in multiple repos\n"]
    for pr in prs:
        parts.append(f"*{pr['repo']}:* {pr['pr_url']}")
        parts.append(f"  `{pr['branch']}` → `{pr['base']}`")
    return "\n".join(parts)


def format_skipped(user_id: str) -> str:
    """Formats a message when the user skips the fix."""
    return f":x: Skipped by <@{user_id}>"


def format_error(stage: str, error_message: str) -> str:
    """Formats a pipeline error message."""
    return f":warning: Pipeline failed at *{stage}* stage\nError: {error_message}"


def format_not_backend(ticket_key: str) -> str:
    """Formats a message when a frontend ticket is not supported."""
    return (
        f":next_track_button: {ticket_key} — Frontend tickets are not supported yet. "
        f"Only backend tickets can be auto-fixed."
    )


def format_ask_repo(ticket_key: str, repos_list: str) -> str:
    """Formats a prompt asking the user to pick a repo from the available list."""
    return (
        f"I couldn't determine which repo {ticket_key} belongs to.\n"
        f"Please reply with the repo name from the list below:\n\n"
        f"{repos_list}"
    )


def format_ask_fix_version(ticket_key: str, versions: list[str]) -> str:
    """Formats a prompt asking the user for the target fix version."""
    options = " or ".join(f"`{v}`" for v in versions)
    return (
        f"No fix version found on {ticket_key}.\n"
        f"Which fix version should I target? Reply with {options}."
    )


