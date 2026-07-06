import json
import os
import pytest
from services.reports import ReportManager


def test_save_ticket_info_creates_file(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_ticket_info(
        ticket_key="PROJ-123",
        summary="Fix null pointer (Back-End)",
        repo_name="billing-service",
        base_branch="develop",
        fix_version="v8.2",
        sentry_url="https://sentry.example.com/organizations/acme/issues/12345/",
    )

    path = tmp_path / "PROJ-123" / "01-ticket.md"
    assert path.exists()
    content = path.read_text()
    assert "PROJ-123" in content
    assert "billing-service" in content
    assert "develop" in content
    assert "v8.2" in content
    assert "sentry.example.com" in content


def test_save_ticket_info_without_optional_fields(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_ticket_info(
        ticket_key="PROJ-456",
        summary="Some bug (Back-End)",
        repo_name="core-api",
        base_branch="stage",
    )

    path = tmp_path / "PROJ-456" / "01-ticket.md"
    assert path.exists()
    content = path.read_text()
    assert "PROJ-456" in content
    assert "N/A" in content


def test_save_diagnosis_creates_file(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_diagnosis(
        ticket_key="PROJ-123",
        diagnosis_text="## Root Cause\nNull pointer in UserService\n\n## Risk\nLow",
    )

    assert os.path.exists(path)
    content = open(path).read()
    assert "Root Cause" in content
    assert "Null pointer" in content


def test_save_fix_summary_creates_file(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    verification = {"lint": "passed", "tsc": "passed after 1 fix round"}
    path = rm.save_fix_summary(
        ticket_key="PROJ-123",
        diagnosis_text="## Root Cause\nNull pointer",
        verification_results=verification,
    )

    assert os.path.exists(path)
    content = open(path).read()
    assert "lint" in content
    assert "tsc" in content


def test_save_result_creates_file(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_result(
        ticket_key="PROJ-123",
        outcome="fixed",
        pr_url="https://github.com/org/repo/pull/42",
        branch_name="PROJ-123-fix-null",
        base_branch="develop",
    )

    assert os.path.exists(path)
    content = open(path).read()
    assert "fixed" in content
    assert "pull/42" in content


def test_save_result_skipped(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_result(
        ticket_key="PROJ-456",
        outcome="skipped",
    )

    content = open(path).read()
    assert "skipped" in content


def test_get_diagnosis_path(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_diagnosis(ticket_key="PROJ-123", diagnosis_text="test")
    path = rm.get_diagnosis_path("PROJ-123")
    assert path.endswith("02-diagnosis.md")
    assert os.path.exists(path)


def test_get_fix_summary_path(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_fix_summary(
        ticket_key="PROJ-123",
        diagnosis_text="test",
        verification_results={},
    )
    path = rm.get_fix_summary_path("PROJ-123")
    assert path.endswith("03-fix-summary.md")
    assert os.path.exists(path)


def test_save_metrics_creates_file(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_metrics(
        ticket_key="PROJ-123",
        metrics_text="# PROJ-123 — Pipeline Metrics\n**Model:** claude-sonnet-4-6\n",
    )

    assert os.path.exists(path)
    content = open(path).read()
    assert "Pipeline Metrics" in content
    assert "claude-sonnet-4-6" in content


def test_get_metrics_path(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_metrics(ticket_key="PROJ-123", metrics_text="test")
    path = rm.get_metrics_path("PROJ-123")
    assert path.endswith("05-metrics.md")
    assert os.path.exists(path)


def test_save_fix_summary_multi_repo(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    per_repo_verification = {
        "billing-service": {"lint": "passed", "tsc": "passed"},
        "payment-api": {"lint": "passed", "tsc": "passed after 1 fix round"},
    }
    path = rm.save_fix_summary(
        ticket_key="PROJ-123",
        diagnosis_text="## Root Cause\nEvent mismatch",
        verification_results=per_repo_verification,
    )

    content = open(path).read()
    assert "billing-service" in content
    assert "payment-api" in content


def test_save_result_multi_repo(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_result(
        ticket_key="PROJ-123",
        outcome="fixed",
        pr_url=[
            "https://github.com/org/chat/pull/1",
            "https://github.com/org/emb/pull/2",
        ],
        branch_name="PROJ-123-fix--billing-service",
        base_branch="develop",
    )

    content = open(path).read()
    assert "pull/1" in content
    assert "pull/2" in content


def test_save_failure_context_creates_json(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    rm.save_failure_context(
        ticket_key="PROJ-33129",
        stage="fix",
        outcome="multi_repo_partial_failure",
        error_type="FileNotFoundError",
        error_message="No such file or directory: '/tmp/repos/emb/worktrees/PROJ-33129'",
        context={
            "primary_repo": "acme-job-requests-backend",
            "affected_repos": ["acme-job-requests-backend", "payment-api"],
            "base_branch": "stage",
        },
    )

    path = tmp_path / "PROJ-33129" / "failure-context.json"
    assert path.exists()
    data = json.loads(path.read_text())
    assert data["ticket_key"] == "PROJ-33129"
    assert data["stage"] == "fix"
    assert data["outcome"] == "multi_repo_partial_failure"
    assert data["error_type"] == "FileNotFoundError"
    assert data["context"]["primary_repo"] == "acme-job-requests-backend"
    assert "timestamp" in data


def test_attachments_dir_creates_and_returns(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    d = rm.attachments_dir("PROJ-1")
    assert d == str(tmp_path / "PROJ-1" / "attachments")
    assert os.path.isdir(d)


def test_save_ticket_info_lists_attachments(tmp_path):
    from services.jira_attachments import Attachment, SkippedAttachment

    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_ticket_info(
        ticket_key="PROJ-1", summary="s", repo_name="r", base_branch="develop",
        attachments=[Attachment("shot.png", "/x/shot.png", 145000, "image/png")],
        skipped_attachments=[SkippedAttachment("repro.zip", "type 'zip' not supported")],
    )
    text = open(path).read()
    assert "## Attachments" in text
    assert "shot.png" in text
    assert "Skipped" in text
    assert "repro.zip" in text


def test_save_ticket_info_no_attachments_section_when_empty(tmp_path):
    rm = ReportManager(base_dir=str(tmp_path))
    path = rm.save_ticket_info(ticket_key="PROJ-1", summary="s", repo_name="r", base_branch="develop")
    text = open(path).read()
    assert "## Attachments" not in text
