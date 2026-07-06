# services/sentry.py
from __future__ import annotations

import json
import logging
import os
import subprocess
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

MAX_REQUEST_BODY_SIZE = 10 * 1024  # 10KB


@dataclass
class SentryIssue:
    """Data container for a Sentry error issue (like a TypeScript interface)."""
    issue_id: str
    title: str
    project_slug: str
    event_count: int
    first_seen: str
    last_seen: str
    tags: dict[str, str]
    stacktrace: list[dict]
    breadcrumbs: list[dict] = field(default_factory=list)
    culprit: str = ""
    request_method: str = ""
    request_url: str = ""
    request_data: dict | str | None = None
    request_headers: dict[str, str] = field(default_factory=dict)
    extra_context: dict = field(default_factory=dict)
    replay_id: str = ""
    all_events: list[dict] = field(default_factory=list)
    tag_anomalies: list[str] = field(default_factory=list)


def parse_event_stacktrace(event_data: dict) -> list[dict]:
    """Extract stack trace frames from a Sentry event's exception entries."""
    frames = []
    for entry in event_data.get("entries", []):
        if entry.get("type") != "exception":
            continue
        for exc in (entry.get("data") or {}).get("values", []):
            for frame in (exc.get("stacktrace") or {}).get("frames", []):
                context_lines = frame.get("context", [])
                context_str = "\n".join(
                    f"{line[0]}: {line[1]}" for line in context_lines
                ) if context_lines else ""
                frames.append({
                    "filename": frame.get("filename", ""),
                    "line": frame.get("lineNo"),
                    "column": frame.get("colNo"),
                    "function": frame.get("function", ""),
                    "context": context_str,
                })
    return frames


def _run_sentry_cli(args: list[str], sentry_url: str, auth_token: str, timeout: float = 30.0) -> dict:
    """Run sentry CLI command and return parsed JSON output."""
    env = {
        **os.environ,
        "SENTRY_AUTH_TOKEN": auth_token,
        "SENTRY_URL": sentry_url,
    }
    cmd = ["sentry"] + args + ["--json"]
    logger.info(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    if result.returncode != 0:
        raise RuntimeError(f"sentry CLI failed: {result.stderr[:500]}")
    return json.loads(result.stdout)


def format_sentry_context(issue: SentryIssue) -> str:
    """Format a SentryIssue into a markdown string for the diagnosis prompt."""
    lines = [
        f"## Sentry Issue #{issue.issue_id}",
        f"**Error:** {issue.title}",
    ]

    if issue.culprit:
        lines.append(f"**Culprit:** {issue.culprit}")
    if issue.request_method and issue.request_url:
        lines.append(f"**HTTP Endpoint:** {issue.request_method} {issue.request_url}")

    lines.extend([
        f"**Project:** {issue.project_slug}",
        f"**Occurrences:** {issue.event_count}",
        f"**First seen:** {issue.first_seen}",
        f"**Last seen:** {issue.last_seen}",
    ])

    if issue.replay_id:
        lines.append(f"**Session Replay:** available (replay_id: {issue.replay_id}) — can verify user behavior")

    if issue.tag_anomalies:
        lines.append("\n**⚠ Tag Anomalies:**")
        for anomaly in issue.tag_anomalies:
            lines.append(f"- {anomaly}")

    if issue.tags:
        lines.append(f"**Tags:** {issue.tags}")

    # Request Body
    lines.append("\n### Request Body")
    if issue.request_data is not None:
        if isinstance(issue.request_data, dict):
            body_str = json.dumps(issue.request_data, indent=2, ensure_ascii=False)
            fence = "```json"
        else:
            body_str = str(issue.request_data)
            fence = "```"
        if len(body_str) > MAX_REQUEST_BODY_SIZE:
            original_size = len(body_str)
            body_str = body_str[:MAX_REQUEST_BODY_SIZE] + f"\n... (truncated, {original_size} bytes total)"
        lines.append(f"{fence}\n{body_str}\n```")
    else:
        lines.append("No request data available")

    # Request Headers
    lines.append("\n### Request Headers")
    if issue.request_headers:
        for key, value in issue.request_headers.items():
            lines.append(f"- {key}: {value}")
    else:
        lines.append("No headers available")

    # Extra Context
    lines.append("\n### Extra Context")
    if issue.extra_context:
        for key, value in issue.extra_context.items():
            lines.append(f"- {key}: {value}")
    else:
        lines.append("No extra context available")

    if issue.stacktrace:
        lines.append("\n### Stack Trace")
        for frame in issue.stacktrace:
            lines.append(
                f"- `{frame['filename']}:{frame['line']}` in `{frame['function']}`"
            )
            if frame.get("context"):
                lines.append(f"  ```\n  {frame['context']}\n  ```")

    if issue.breadcrumbs:
        lines.append("\n### Breadcrumbs")
        # Show all HTTP breadcrumbs with details (timestamps, URLs, status codes)
        http_crumbs = [c for c in issue.breadcrumbs if c.get("category") == "http"]
        if http_crumbs:
            lines.append("#### HTTP calls")
            for crumb in http_crumbs:
                data = crumb.get("data", {})
                ts = crumb.get("timestamp", "?")
                method = data.get("method", "?")
                url = data.get("url", "?")
                status = data.get("status_code", "?")
                lines.append(f"- [{ts}] {method} {url} → {status}")
        # Show last 10 console breadcrumbs
        console_crumbs = [c for c in issue.breadcrumbs if c.get("category") == "console"]
        if console_crumbs:
            lines.append("#### Console")
            for crumb in console_crumbs[-10:]:
                msg = crumb.get("message", "")
                if len(msg) > 300:
                    msg = msg[:300] + "..."
                lines.append(f"- [{crumb.get('timestamp', '?')}] {msg}")

    # All events summary (detect duplicate requests, patterns)
    if issue.all_events and len(issue.all_events) > 1:
        lines.append("\n### All Events")
        lines.append(f"Total events: {len(issue.all_events)}")
        for evt in issue.all_events:
            lines.append(f"- [{evt.get('timestamp', '?')}] event {evt.get('id', '?')[:12]}")

    return "\n".join(lines)


def _detect_tag_anomalies(tags: dict[str, str]) -> list[str]:
    """Flag suspicious tag combinations that may indicate scope pollution or data issues."""
    anomalies = []
    status_code = tags.get("http.status_code", "")
    level = tags.get("level", "")
    if status_code == "200" and level == "error":
        anomalies.append(
            f"http.status_code is 200 but level is error — "
            f"possible scope pollution (another request's context leaked into this error)"
        )
    return anomalies


def _fetch_all_events(
    issue_id: str, sentry_url: str, auth_token: str
) -> list[dict]:
    """Fetch all events for an issue to detect patterns (duplicates, timing)."""
    try:
        events = _run_sentry_cli(
            ["api", f"issues/{issue_id}/events/"],
            sentry_url=sentry_url,
            auth_token=auth_token,
        )
        return [
            {
                "id": e.get("eventID", e.get("id", "")),
                "timestamp": e.get("dateCreated", ""),
                "message": e.get("message", e.get("title", "")),
            }
            for e in events
        ]
    except Exception as e:
        logger.warning(f"Failed to fetch all events for issue {issue_id}: {e}")
        return []


def fetch_issue_sync(
    issue_id: str, sentry_base_url: str, sentry_auth_token: str, sentry_org: str, project_slug: str
) -> SentryIssue:
    """Fetch a Sentry issue by ID using sentry CLI, returns SentryIssue."""
    issue_data = _run_sentry_cli(
        ["api", f"issues/{issue_id}/"],
        sentry_url=sentry_base_url,
        auth_token=sentry_auth_token,
    )

    event_data = _run_sentry_cli(
        ["api", f"issues/{issue_id}/events/latest/"],
        sentry_url=sentry_base_url,
        auth_token=sentry_auth_token,
    )

    # Parse tags from event (event tags have key/value, issue tags don't)
    tags = {tag["key"]: tag["value"] for tag in event_data.get("tags", [])}

    # Parse stacktrace from event
    stacktrace = parse_event_stacktrace(event_data)

    # Parse breadcrumbs from event entries
    breadcrumbs = []
    for entry in event_data.get("entries", []):
        if entry.get("type") == "breadcrumbs":
            breadcrumbs = (entry.get("data") or {}).get("values", [])
            break

    # Parse request from event entries
    request_method = ""
    request_url = ""
    request_data = None
    request_headers: dict[str, str] = {}
    for entry in event_data.get("entries", []):
        if entry.get("type") == "request":
            req = entry.get("data", {})
            request_method = req.get("method", "")
            request_url = req.get("url", "")
            request_data = req.get("data")
            headers_list = req.get("headers", [])
            request_headers = {h[0]: h[1] for h in headers_list}
            break

    # Parse contexts
    extra_context = event_data.get("contexts") or {}

    # Extract replay_id from contexts
    replay_id = (extra_context.get("replay") or {}).get("replay_id", "")

    # Detect tag anomalies
    tag_anomalies = _detect_tag_anomalies(tags)

    # Fetch all events for the issue (detect duplicate requests, patterns)
    all_events = _fetch_all_events(issue_id, sentry_base_url, sentry_auth_token)

    return SentryIssue(
        issue_id=str(issue_data.get("id", "")),
        title=issue_data.get("title", ""),
        project_slug=(issue_data.get("project") or {}).get("slug", project_slug),
        event_count=int(issue_data.get("count", 0)),
        first_seen=issue_data.get("firstSeen", ""),
        last_seen=issue_data.get("lastSeen", ""),
        tags=tags,
        stacktrace=stacktrace,
        breadcrumbs=breadcrumbs,
        culprit=issue_data.get("culprit", ""),
        request_method=request_method,
        request_url=request_url,
        request_data=request_data,
        request_headers=request_headers,
        extra_context=extra_context,
        replay_id=replay_id,
        all_events=all_events,
        tag_anomalies=tag_anomalies,
    )
