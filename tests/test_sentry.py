# tests/test_sentry.py
import json
import pytest
from unittest.mock import patch, MagicMock


def test_format_sentry_context_with_http_endpoint():
    """Format Sentry data including HTTP endpoint info for diagnosis prompt."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="18594",
        title="Error: workflowStateId must be defined",
        project_slug="billing-service",
        event_count=1,
        first_seen="2026-03-13T12:51:35Z",
        last_seen="2026-03-13T12:51:35Z",
        tags={"environment": "production", "transaction": "POST /api/pipelines/move"},
        stacktrace=[],
        breadcrumbs=[],
        culprit="POST /api/pipelines/move",
        request_method="POST",
        request_url="http://semester.api.acme.ai/api/pipelines/move",
    )

    text = format_sentry_context(issue)
    assert "POST /api/pipelines/move" in text
    assert "**Culprit:**" in text
    assert "**HTTP Endpoint:** POST http://semester.api.acme.ai/api/pipelines/move" in text


def test_parse_sentry_event_stacktrace():
    """Parse stack trace from a Sentry event."""
    from services.sentry import parse_event_stacktrace

    event_data = {
        "entries": [
            {
                "type": "exception",
                "data": {
                    "values": [
                        {
                            "type": "TypeError",
                            "value": "Cannot read properties of undefined",
                            "stacktrace": {
                                "frames": [
                                    {
                                        "filename": "src/services/PipelinesOrchestrator.js",
                                        "lineNo": 170,
                                        "colNo": 15,
                                        "function": "getState",
                                        "context": [
                                            [168, "  async getState(pipelineId) {"],
                                            [169, "    const pipeline = await this.repo.find(pipelineId);"],
                                            [170, "    return pipeline.workflowStateId.toString();"],
                                        ],
                                    }
                                ]
                            },
                        }
                    ]
                },
            }
        ]
    }

    result = parse_event_stacktrace(event_data)
    assert len(result) > 0
    assert result[0]["filename"] == "src/services/PipelinesOrchestrator.js"
    assert result[0]["line"] == 170
    assert result[0]["function"] == "getState"


def test_format_sentry_context():
    """Format Sentry data into a text context for Claude Code."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="14990",
        title="TypeError: Cannot read properties of undefined",
        project_slug="billing-service",
        event_count=42,
        first_seen="2025-01-15T10:00:00Z",
        last_seen="2025-02-20T14:30:00Z",
        tags={"environment": "production"},
        stacktrace=[
            {
                "filename": "src/services/PipelinesOrchestrator.js",
                "line": 170,
                "function": "getState",
                "context": "return pipeline.workflowStateId.toString();",
            }
        ],
        breadcrumbs=[],
    )

    text = format_sentry_context(issue)
    assert "TypeError" in text
    assert "PipelinesOrchestrator.js" in text
    assert "170" in text
    assert "42" in text


def test_format_sentry_context_minimal():
    """Minimal SentryIssue with no stacktrace, breadcrumbs, or HTTP info."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
    )
    text = format_sentry_context(issue)
    assert "Error" in text
    assert "Stack Trace" not in text
    assert "Breadcrumbs" not in text
    assert "Culprit" not in text


def test_fetch_issue_sync_calls_sentry_cli():
    """fetch_issue_sync calls sentry CLI for issue and event data."""
    from services.sentry import fetch_issue_sync

    issue_json = json.dumps({
        "id": "123", "title": "Error", "culprit": "POST /api/test",
        "count": 5, "firstSeen": "2026-01-01", "lastSeen": "2026-03-01",
        "project": {"slug": "test"},
        "tags": [{"key": "environment", "name": "Environment", "totalValues": 1}],
    })

    event_json = json.dumps({
        "id": "abc123",
        "tags": [{"key": "environment", "value": "production"}],
        "entries": [
            {"type": "exception", "data": {"values": [{"type": "Error", "value": "test", "stacktrace": {"frames": [{"filename": "test.ts", "lineNo": 10, "function": "testFn", "context": []}]}}]}},
            {"type": "request", "data": {"method": "POST", "url": "http://api.test.com/search", "data": {"filter": {"type": "date"}}, "headers": [["Content-Type", "application/json"]]}},
            {"type": "breadcrumbs", "data": {"values": [{"category": "http", "message": "GET /api/health"}]}},
        ],
        "contexts": {"browser": {"name": "Chrome"}},
    })

    events_list_json = json.dumps([
        {"eventID": "abc123", "dateCreated": "2026-03-26T14:21:24Z", "title": "Error"},
        {"eventID": "def456", "dateCreated": "2026-03-13T12:51:35Z", "title": "Error"},
    ])

    mock_results = [
        MagicMock(returncode=0, stdout=issue_json, stderr=""),
        MagicMock(returncode=0, stdout=event_json, stderr=""),
        MagicMock(returncode=0, stdout=events_list_json, stderr=""),
    ]

    with patch("subprocess.run", side_effect=mock_results) as mock_run:
        result = fetch_issue_sync("123", "https://sentry.test.com", "test-token", "test-org", "test")

    assert mock_run.call_count == 3
    assert result.issue_id == "123"
    assert result.title == "Error"
    assert result.tags == {"environment": "production"}
    assert result.request_method == "POST"
    assert result.request_url == "http://api.test.com/search"
    assert result.request_data == {"filter": {"type": "date"}}
    assert result.request_headers == {"Content-Type": "application/json"}
    assert result.extra_context == {"browser": {"name": "Chrome"}}
    assert len(result.stacktrace) == 1
    assert result.stacktrace[0]["filename"] == "test.ts"
    assert len(result.breadcrumbs) == 1
    assert result.breadcrumbs[0]["category"] == "http"
    assert len(result.all_events) == 2
    assert result.all_events[0]["id"] == "abc123"


def test_format_sentry_context_with_request_body():
    """SentryIssue with request_data shows Request Body section."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        request_data={"filter": {"type": "date"}},
    )
    text = format_sentry_context(issue)
    assert "### Request Body" in text
    assert '"filter"' in text
    assert "```json" in text


def test_format_sentry_context_no_request_data():
    """SentryIssue without request_data shows placeholder."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
    )
    text = format_sentry_context(issue)
    assert "No request data available" in text


def test_format_request_headers():
    """Request headers are formatted as a list."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        request_headers={"Content-Type": "application/json", "Authorization": "Bearer xxx"},
    )
    text = format_sentry_context(issue)
    assert "### Request Headers" in text
    assert "- Content-Type: application/json" in text
    assert "- Authorization: Bearer xxx" in text


def test_format_extra_context():
    """Extra context is formatted as a list."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        extra_context={"browser": {"name": "Chrome"}},
    )
    text = format_sentry_context(issue)
    assert "### Extra Context" in text
    assert "- browser:" in text


def test_request_data_truncation():
    """Request body > 10KB is truncated."""
    from services.sentry import SentryIssue, format_sentry_context, MAX_REQUEST_BODY_SIZE

    large_body = "x" * (MAX_REQUEST_BODY_SIZE + 1000)
    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        request_data=large_body,
    )
    text = format_sentry_context(issue)
    assert "truncated" in text
    assert "bytes total" in text


def test_run_sentry_cli():
    """_run_sentry_cli calls subprocess and parses JSON."""
    from services.sentry import _run_sentry_cli

    mock_result = MagicMock(returncode=0, stdout='{"ok": true}', stderr="")
    with patch("subprocess.run", return_value=mock_result) as mock_run:
        result = _run_sentry_cli(["api", "issues/123/"], sentry_url="https://sentry.test.com", auth_token="tok")

    assert result == {"ok": True}
    mock_run.assert_called_once()
    cmd = mock_run.call_args[0][0]
    assert cmd == ["sentry", "api", "issues/123/", "--json"]


def test_detect_tag_anomalies_status_200_error():
    """Flag http.status_code: 200 on error level as anomaly."""
    from services.sentry import _detect_tag_anomalies

    anomalies = _detect_tag_anomalies({"http.status_code": "200", "level": "error"})
    assert len(anomalies) == 1
    assert "scope pollution" in anomalies[0]


def test_detect_tag_anomalies_no_issues():
    """No anomalies when tags are consistent."""
    from services.sentry import _detect_tag_anomalies

    assert _detect_tag_anomalies({"http.status_code": "500", "level": "error"}) == []
    assert _detect_tag_anomalies({"http.status_code": "200", "level": "info"}) == []
    assert _detect_tag_anomalies({}) == []


def test_format_replay_id():
    """Session replay ID appears in formatted output when present."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        replay_id="abc123-replay",
    )
    text = format_sentry_context(issue)
    assert "Session Replay" in text
    assert "abc123-replay" in text


def test_format_tag_anomalies():
    """Tag anomalies appear in formatted output."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        tag_anomalies=["http.status_code is 200 but level is error"],
    )
    text = format_sentry_context(issue)
    assert "Tag Anomalies" in text
    assert "http.status_code is 200" in text


def test_format_http_breadcrumbs():
    """HTTP breadcrumbs show URL, timestamp, and status code."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=0, first_seen="", last_seen="",
        tags={}, stacktrace=[],
        breadcrumbs=[
            {"category": "http", "timestamp": "2026-03-26T14:21:24Z", "data": {"method": "GET", "url": "http://es:9200/idx/_doc/123", "status_code": 200}},
            {"category": "console", "timestamp": "2026-03-26T14:21:25Z", "message": "Error: something failed"},
        ],
    )
    text = format_sentry_context(issue)
    assert "#### HTTP calls" in text
    assert "GET http://es:9200/idx/_doc/123" in text
    assert "200" in text
    assert "#### Console" in text
    assert "Error: something failed" in text


def test_format_all_events():
    """Multiple events shown in All Events section."""
    from services.sentry import SentryIssue, format_sentry_context

    issue = SentryIssue(
        issue_id="1", title="Error", project_slug="test",
        event_count=2, first_seen="", last_seen="",
        tags={}, stacktrace=[], breadcrumbs=[],
        all_events=[
            {"id": "abc123", "timestamp": "2026-03-26T14:21:24Z"},
            {"id": "def456", "timestamp": "2026-03-13T12:51:35Z"},
        ],
    )
    text = format_sentry_context(issue)
    assert "### All Events" in text
    assert "Total events: 2" in text
    assert "abc123" in text
