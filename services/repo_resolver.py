# services/repo_resolver.py
from __future__ import annotations


def resolve_repo(
    repos_config: dict,
    sentry_project_name: str | None,
    ticket_summary: str,
    ticket_description: str,
) -> str | None:
    """Determine which repository a bug belongs to.

    Resolution strategy (in priority order):
      1. Direct match on the Sentry project name.
      2. Keyword-based scan of ticket summary and description.

    Returns the repo name (e.g. "core-api") or None if unresolved.
    """
    # Priority 1: Direct Sentry project name match
    if sentry_project_name and sentry_project_name in repos_config:
        return repos_config[sentry_project_name]["repo"]

    # Priority 2: Scan ticket text for repo keywords
    text = f"{ticket_summary} {ticket_description}".lower()
    candidates: list[tuple[int, int, str]] = []

    for _project_name, info in repos_config.items():
        repo_name = info["repo"]
        keywords = repo_name.replace("-", " ").split()
        significant = [k for k in keywords if k not in ("acme", "backend", "back", "end")]
        if not significant:
            continue

        score = sum(1 for k in significant if k in text)
        if score > 0:
            # Tie-break: prefer repos where a higher fraction of keywords matched
            candidates.append((score, len(significant), repo_name))

    if candidates:
        # Sort by: score desc, then keyword count asc (more specific match wins)
        candidates.sort(key=lambda c: (-c[0], c[1]))
        return candidates[0][2]

    return None


def get_available_repos_list(repos_config: dict) -> str:
    """Return a formatted, sorted list of available repos for Slack fallback."""
    repos = sorted(info["repo"] for info in repos_config.values())
    return "\n".join(f"\u2022 `{repo}`" for repo in repos)
