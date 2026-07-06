# tests/test_bot.py
import pytest


def test_extract_jira_url_from_message():
    from slack.bot import extract_jira_url

    assert extract_jira_url("Check https://your-org.atlassian.net/browse/PROJ-32613") == \
        "https://your-org.atlassian.net/browse/PROJ-32613"
    assert extract_jira_url("no url here") is None
    # Slack wraps URLs in angle brackets
    assert extract_jira_url("<https://your-org.atlassian.net/browse/PROJ-123>") == \
        "https://your-org.atlassian.net/browse/PROJ-123"


def test_should_process_message():
    from slack.bot import should_process_message

    # Normal user message with Jira URL
    assert should_process_message({
        "text": "https://your-org.atlassian.net/browse/PROJ-123",
        "user": "U123",
    }) is True

    # Bot message — skip
    assert should_process_message({
        "text": "https://your-org.atlassian.net/browse/PROJ-123",
        "bot_id": "B123",
    }) is False

    # Thread reply — skip (only top-level messages trigger)
    assert should_process_message({
        "text": "https://your-org.atlassian.net/browse/PROJ-123",
        "user": "U123",
        "thread_ts": "1234.5678",
        "ts": "1234.9999",
    }) is False

    # No Jira URL — skip
    assert should_process_message({
        "text": "just a regular message",
        "user": "U123",
    }) is False


def test_extract_jira_url_multiple_urls():
    """First Jira URL is extracted when message contains multiple."""
    from slack.bot import extract_jira_url

    text = "Check https://your-org.atlassian.net/browse/PROJ-100 and https://your-org.atlassian.net/browse/PROJ-200"
    assert extract_jira_url(text) == "https://your-org.atlassian.net/browse/PROJ-100"


def test_should_process_message_top_level_thread_start():
    """Top-level message that starts a thread (ts == thread_ts) should be processed."""
    from slack.bot import should_process_message

    assert should_process_message({
        "text": "https://your-org.atlassian.net/browse/PROJ-123",
        "user": "U123",
        "thread_ts": "1234.5678",
        "ts": "1234.5678",
    }) is True


def test_should_process_message_no_text():
    """Message with no text field is ignored."""
    from slack.bot import should_process_message

    assert should_process_message({"user": "U123"}) is False
