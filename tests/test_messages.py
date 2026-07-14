# tests/test_messages.py
import pytest


def test_format_pr_created_message():
    from slack.messages import format_pr_created

    msg = format_pr_created(
        pr_url="https://github.com/your-org/billing-service/pull/456",
        branch_name="PROJ-32613-fix-null-pipeline",
        base_branch="stage",
    )
    assert "https://github.com" in msg
    assert "PROJ-32613" in msg
    assert "stage" in msg


def test_format_skipped_message():
    from slack.messages import format_skipped

    msg = format_skipped()
    assert "Skipped" in msg
    assert "<@" not in msg  # no raw mention markup — message is channel-neutral


def test_format_error_message():
    from slack.messages import format_error

    msg = format_error("diagnosis", "Connection timeout")
    assert "diagnosis" in msg
    assert "timeout" in msg.lower()


def test_format_not_backend_message():
    from slack.messages import format_not_backend

    msg = format_not_backend("PROJ-32786")
    assert "PROJ-32786" in msg


def test_format_ask_repo_message():
    from slack.messages import format_ask_repo

    msg = format_ask_repo("PROJ-32613")
    assert "PROJ-32613" in msg
    # options are rendered by the channel adapter, not embedded in the prompt
    assert "•" not in msg


def test_format_short_diagnostic():
    from slack.messages import format_short_diagnostic

    msg = format_short_diagnostic(
        ticket_key="PROJ-123",
        repo_name="billing-service",
        base_branch="develop",
        root_cause="NullPointerException in UserService.getProfile()",
        risk_text="Low",
    )
    assert "PROJ-123" in msg
    assert "billing-service" in msg
    assert "develop" in msg
    assert ":large_green_circle:" in msg
    assert "fix" in msg.lower()
    assert "skip" in msg.lower()
    assert "attached report" in msg


def test_format_short_diagnostic_high_risk():
    from slack.messages import format_short_diagnostic

    msg = format_short_diagnostic(
        ticket_key="PROJ-456",
        repo_name="core-api",
        base_branch="stage",
        root_cause="Race condition in payment processing",
        risk_text="High — affects production payments",
    )
    assert ":red_circle:" in msg


def test_format_short_diagnostic_multi_repo():
    from slack.messages import format_short_diagnostic

    msg = format_short_diagnostic(
        ticket_key="PROJ-123",
        repo_name="billing-service",
        base_branch="develop",
        root_cause="Event schema mismatch",
        risk_text="Medium",
        affected_repos=["billing-service", "payment-api"],
    )
    assert "billing-service" in msg
    assert "payment-api" in msg
    assert "PROJ-123" in msg


def test_format_short_diagnostic_single_repo_unchanged():
    from slack.messages import format_short_diagnostic

    msg = format_short_diagnostic(
        ticket_key="PROJ-123",
        repo_name="billing-service",
        base_branch="develop",
        root_cause="Null pointer",
        risk_text="Low",
    )
    assert "billing-service" in msg
    assert "PROJ-123" in msg


def test_format_pr_created_multi():
    from slack.messages import format_pr_created_multi

    prs = [
        {"repo": "billing-service", "pr_url": "https://github.com/org/chat/pull/1", "branch": "PROJ-123--billing-service", "base": "develop"},
        {"repo": "payment-api", "pr_url": "https://github.com/org/emb/pull/2", "branch": "PROJ-123--emb", "base": "develop"},
    ]
    msg = format_pr_created_multi(prs)
    assert "billing-service" in msg
    assert "payment-api" in msg
    assert "pull/1" in msg
    assert "pull/2" in msg


def test_format_error_long_message():
    from slack.messages import format_error

    long_error = "billing-service: RuntimeError timed out; payment-api: Fix failed after 3 retries"
    msg = format_error("fix", f"Multi-repo fix failed: {long_error}")
    assert "billing-service" in msg
    assert "payment-api" in msg
    assert "fix" in msg
