# tests/test_jira.py
import pytest
from unittest.mock import patch, MagicMock


def test_parse_ticket_key_from_url():
    from services.jira import parse_ticket_key

    assert parse_ticket_key("https://your-org.atlassian.net/browse/PROJ-32613") == "PROJ-32613"
    assert parse_ticket_key("https://your-org.atlassian.net/browse/PROJ-123") == "PROJ-123"
    assert parse_ticket_key("Check this: https://your-org.atlassian.net/browse/PROJ-32613 please") == "PROJ-32613"
    assert parse_ticket_key("no ticket here") is None


def test_parse_sentry_link_from_description():
    from services.jira import parse_sentry_info

    description = (
        "Sentry Issue: [BILLING-SERVICE-5DB]"
        "(https://sentry.example.com/organizations/acme/issues/14990/"
        "?referrer=jira_integration)"
    )
    result = parse_sentry_info(description)
    assert result is not None
    assert result["project_name"] == "BILLING-SERVICE"
    assert result["issue_id"] == "14990"
    assert "sentry.example.com" in result["url"]


def test_parse_sentry_link_no_match():
    from services.jira import parse_sentry_info

    assert parse_sentry_info("No sentry link here") is None


def test_detect_backend_from_title():
    from services.jira import is_backend_ticket

    assert is_backend_ticket("Fix pipeline crash (Back-End)") is True
    assert is_backend_ticket("Fix pipeline crash (back-end)") is True
    assert is_backend_ticket("Fix pipeline crash (BACK-END)") is True
    assert is_backend_ticket("Fix UI layout (Front-End)") is False
    assert is_backend_ticket("Fix something without label") is False


def test_parse_fix_version():
    from services.jira import parse_fix_version

    fix_versions = [{"name": "v8.1.1", "id": "10174"}]
    assert parse_fix_version(fix_versions) == "v8.1.1"

    assert parse_fix_version([]) is None
    assert parse_fix_version(None) is None


def test_generate_branch_name():
    from services.jira import generate_branch_name

    result = generate_branch_name("PROJ-32613", "Fix NullPointerException in PipelinesOrchestrator (Back-End)")
    assert result.startswith("PROJ-32613-")
    assert "back-end" not in result.lower()
    assert len(result) <= 80


def test_fetch_ticket_extracts_sentry_info():
    from services.jira import fetch_ticket

    raw = {
        "fields": {
            "summary": "NullPointerException in PipelinesOrchestrator (Back-End)",
            "description": {
                "type": "doc",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {"type": "text", "text": "Sentry Issue: "},
                            {
                                "type": "text",
                                "text": "BILLING-SERVICE-5DB",
                                "marks": [
                                    {
                                        "type": "link",
                                        "attrs": {
                                            "href": "https://sentry.example.com/organizations/acme/issues/14990/?referrer=jira_integration"
                                        },
                                    }
                                ],
                            },
                        ],
                    }
                ],
            },
            "fixVersions": [{"name": "v8.1.1", "id": "10174"}],
            "comment": {"comments": []},
            "attachment": [],
        }
    }
    with patch("services.jira._run_jira_view", return_value=raw):
        ticket = fetch_ticket("PROJ-123")

    assert ticket.key == "PROJ-123"
    assert "NullPointerException" in ticket.summary
    assert ticket.fix_version == "v8.1.1"
    assert ticket.is_backend is True
    assert ticket.sentry_info is not None
    assert ticket.sentry_info["issue_id"] == "14990"


def test_fetch_ticket_no_description():
    from services.jira import fetch_ticket

    raw = {
        "fields": {
            "summary": "Simple bug (Back-End)",
            "description": None,
            "fixVersions": [],
            "comment": {"comments": []},
            "attachment": [],
        }
    }
    with patch("services.jira._run_jira_view", return_value=raw):
        ticket = fetch_ticket("PROJ-456")

    assert ticket.key == "PROJ-456"
    assert ticket.description == ""
    assert ticket.fix_version is None
    assert ticket.sentry_info is None


def test_generate_branch_name_with_repo_suffix():
    from services.jira import generate_branch_name

    base = generate_branch_name("PROJ-123", "Fix null pointer (Back-End)")
    suffixed = f"{base}--billing-service"
    assert "--billing-service" in suffixed
    assert suffixed.startswith("PROJ-123-")
    assert len(suffixed) <= 120


def test_fetch_ticket_parses_cli_json():
    from services.jira import fetch_ticket

    raw = {
        "fields": {
            "summary": "Crash on save (Back-End)",
            "description": {"type": "doc", "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": "boom"}]}
            ]},
            "fixVersions": [{"name": "v8.2"}],
            "comment": {"comments": []},
            "attachment": [],
        }
    }
    with patch("services.jira._run_jira_view", return_value=raw):
        ticket = fetch_ticket("PROJ-1")

    assert ticket.key == "PROJ-1"
    assert ticket.summary == "Crash on save (Back-End)"
    assert ticket.description == "boom"
    assert ticket.fix_version == "v8.2"
    assert ticket.is_backend is True
    assert ticket.attachments == []
    assert ticket.skipped_attachments == []


def test_fetch_ticket_downloads_filtered_attachments(tmp_path):
    from services.jira import fetch_ticket
    from services.jira_attachments import Attachment

    raw = {
        "fields": {
            "summary": "Bug (Back-End)",
            "description": None,
            "fixVersions": [],
            "comment": {"comments": []},
            "attachment": [
                {"filename": "shot.png", "size": 10, "mimeType": "image/png", "content": "u1"},
                {"filename": "repro.zip", "size": 10, "mimeType": "application/zip", "content": "u2"},
            ],
        }
    }
    fake = Attachment("shot.png", str(tmp_path / "shot.png"), 10, "image/png")
    with patch("services.jira._run_jira_view", return_value=raw), \
         patch("services.jira.download_attachment", return_value=fake) as dl:
        ticket = fetch_ticket("PROJ-2", attachments_dir=str(tmp_path),
                              jira_email="e@x.com", jira_api_token="tok")

    assert [a.filename for a in ticket.attachments] == ["shot.png"]
    assert [s.filename for s in ticket.skipped_attachments] == ["repro.zip"]
    dl.assert_called_once()


def test_fetch_ticket_skips_attachments_when_no_dir():
    from services.jira import fetch_ticket

    raw = {"fields": {"summary": "x (Back-End)", "description": None, "fixVersions": [],
                      "comment": {"comments": []},
                      "attachment": [{"filename": "a.png", "size": 1, "mimeType": "image/png", "content": "u"}]}}
    with patch("services.jira._run_jira_view", return_value=raw), \
         patch("services.jira.download_attachment") as dl:
        ticket = fetch_ticket("PROJ-3")

    assert ticket.attachments == []
    dl.assert_not_called()
