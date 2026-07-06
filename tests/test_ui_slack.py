# tests/test_ui_slack.py
from unittest.mock import MagicMock, patch, call
import pytest


@pytest.fixture
def slack_ui():
    from slack.adapter import SlackUI

    client = MagicMock()
    wait_for_reply = MagicMock()
    return SlackUI(
        client=client,
        channel="C123",
        message_ts="1234.5678",
        wait_for_reply=wait_for_reply,
    )


def test_on_stage_start_adds_reaction(slack_ui):
    from pipeline.ui import Stage

    slack_ui.on_stage_start(Stage.DIAGNOSIS)
    slack_ui.client.reactions_add.assert_called_once_with(
        channel="C123", timestamp="1234.5678", name="eyes",
    )


def test_on_stage_end_removes_reaction(slack_ui):
    from pipeline.ui import Stage

    slack_ui.on_stage_end(Stage.DIAGNOSIS, 120.0)
    slack_ui.client.reactions_remove.assert_called_once_with(
        channel="C123", timestamp="1234.5678", name="eyes",
    )


def test_show_message_posts_to_thread(slack_ui):
    slack_ui.show_message("Hello")
    slack_ui.client.chat_postMessage.assert_called_once_with(
        channel="C123", thread_ts="1234.5678", text="Hello",
    )


def test_ask_approval_returns_fix(slack_ui):
    slack_ui.wait_for_reply.return_value = {"text": "fix", "user": "U123"}
    result = slack_ui.ask_approval("summary", "/tmp/report.md")
    assert result == "fix"


def test_ask_approval_retries_on_unrecognized(slack_ui):
    slack_ui.wait_for_reply.side_effect = [
        {"text": "what?", "user": "U123"},
        {"text": "fix", "user": "U123"},
    ]
    result = slack_ui.ask_approval("summary", "/tmp/report.md")
    assert result == "fix"
    # Posted retry message after first unrecognized reply
    assert slack_ui.client.chat_postMessage.call_count >= 2


def test_ask_approval_defaults_to_skip_after_max_retries(slack_ui):
    slack_ui.wait_for_reply.return_value = {"text": "blah", "user": "U123"}
    result = slack_ui.ask_approval("summary", "/tmp/report.md")
    assert result == "skip"


def test_ask_choice_returns_reply_text(slack_ui):
    slack_ui.wait_for_reply.return_value = {"text": "billing-service", "user": "U123"}
    result = slack_ui.ask_choice("Pick a repo:", ["billing-service", "acme-api"])
    assert result == "billing-service"


def test_show_result_fixed_adds_checkmark(slack_ui):
    slack_ui.show_result("fixed", "https://github.com/org/repo/pull/123")
    slack_ui.client.reactions_add.assert_called_with(
        channel="C123", timestamp="1234.5678", name="white_check_mark",
    )


def test_show_result_no_changes_adds_warning(slack_ui):
    slack_ui.show_result("no_changes", None)
    slack_ui.client.reactions_add.assert_called_with(
        channel="C123", timestamp="1234.5678", name="warning",
    )


def test_upload_file_calls_slack(slack_ui):
    slack_ui.upload_file("/tmp/report.md", "Report")
    slack_ui.client.files_upload_v2.assert_called_once()
