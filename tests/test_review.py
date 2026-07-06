# tests/test_review.py
import json
import pytest
from unittest.mock import patch, MagicMock


def test_reviewer_holds_agent_and_model():
    """Reviewer holds an agent and a model name."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer

    agent = AgentClient()
    reviewer = Reviewer(agent=agent, model="claude-opus-4-7")
    assert reviewer.agent is agent
    assert reviewer.model == "claude-opus-4-7"


def test_run_review_single_reviewer_runs_synchronously():
    """run_review with one reviewer skips ThreadPoolExecutor."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    mock_result = MagicMock()
    mock_result.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "medium", "file": "a.ts", "line": 1, "description": "Issue"}],
        "summary": "Summary",
    })
    mock_result.model = "claude-opus-4-7"
    mock_result.token_usage = MagicMock()

    agent = AgentClient()
    with patch.object(agent, "run", return_value=mock_result) as mock_run:
        result = run_review(
            diff="diff", diagnosis="diag", working_dir="/tmp",
            reviewers=[Reviewer(agent=agent, model="claude-opus-4-7")],
        )

    assert mock_run.call_count == 1
    assert len(result.findings) == 1
    assert result.findings[0].model == "claude-opus-4-7"


def test_run_review_two_reviewers_run_in_parallel():
    """run_review with two reviewers runs both, merges findings, tags by model."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    opus_response = MagicMock()
    opus_response.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "critical", "file": "a.ts", "line": 1, "description": "Opus finding"}],
        "summary": "Opus summary",
    })
    opus_response.model = "claude-opus-4-7"
    opus_response.token_usage = MagicMock()

    gpt_response = MagicMock()
    gpt_response.text = json.dumps({
        "findings": [{"dimension": "security", "severity": "high", "file": "b.ts", "line": 2, "description": "GPT finding"}],
        "summary": "GPT summary",
    })
    gpt_response.model = "gpt-4.1"
    gpt_response.token_usage = MagicMock()

    primary = AgentClient()
    secondary = AgentClient(base_url="http://127.0.0.1:3456")
    with patch.object(primary, "run", return_value=opus_response), \
         patch.object(secondary, "run", return_value=gpt_response):
        result = run_review(
            diff="diff", diagnosis="diag", working_dir="/tmp",
            reviewers=[
                Reviewer(agent=primary, model="claude-opus-4-7"),
                Reviewer(agent=secondary, model="gpt-4.1"),
            ],
        )

    assert len(result.findings) == 2
    models = {f.model for f in result.findings}
    assert models == {"claude-opus-4-7", "gpt-4.1"}
    assert "Opus summary" in result.summary
    assert "GPT summary" in result.summary


def test_run_review_secondary_failure_falls_back_to_primary():
    """If a non-primary reviewer fails, primary findings are still returned."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    opus_response = MagicMock()
    opus_response.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "critical", "file": "a.ts", "line": 1, "description": "Opus finding"}],
        "summary": "Opus summary",
    })
    opus_response.model = "claude-opus-4-7"
    opus_response.token_usage = MagicMock()

    primary = AgentClient()
    secondary = AgentClient(base_url="http://127.0.0.1:3456")
    with patch.object(primary, "run", return_value=opus_response), \
         patch.object(secondary, "run", side_effect=RuntimeError("Router not running")):
        result = run_review(
            diff="diff", diagnosis="diag", working_dir="/tmp",
            reviewers=[
                Reviewer(agent=primary, model="claude-opus-4-7"),
                Reviewer(agent=secondary, model="gpt-4.1"),
            ],
        )

    assert len(result.findings) == 1
    assert result.findings[0].model == "claude-opus-4-7"
    assert "claude-opus-4-7" in result.model
    assert "gpt-4.1" not in result.model


def test_format_review_report_with_findings():
    """Report groups findings by dimension then severity."""
    from services.review.types import ReviewFinding, ReviewResult
    from services.review.report import format_review_report

    result = ReviewResult(
        findings=[
            ReviewFinding(dimension="logic", severity="critical", file="src/foo.ts", line=42, description="Missing null check"),
            ReviewFinding(dimension="patterns", severity="medium", file="src/bar.ts", line=10, description="Violates codebase convention"),
            ReviewFinding(dimension="logic", severity="low", file="src/baz.ts", line=3, description="Use const instead of let"),
        ],
        summary="1 critical, 1 medium, 1 low",
        model="claude-opus-4-7",
    )
    text = format_review_report(result)
    assert "## Summary" in text
    assert "1 critical, 1 medium, 1 low" in text
    assert "## Logic & Correctness" in text
    assert "### Critical" in text
    assert "`src/foo.ts:42`" in text
    assert "## Pattern Compliance" in text
    assert "### Medium" in text


def test_format_review_report_no_findings():
    """Empty findings show 'No issues found'."""
    from services.review.types import ReviewResult
    from services.review.report import format_review_report

    result = ReviewResult(findings=[], summary="No issues found.", model="claude-opus-4-7")
    text = format_review_report(result)
    assert "No issues found" in text
    assert "## Logic" not in text


def test_format_review_report_all_dimensions():
    """All 6 dimensions render with correct labels."""
    from services.review.types import ReviewFinding, ReviewResult
    from services.review.report import format_review_report

    findings = [
        ReviewFinding(dimension="logic", severity="medium", file="a.ts", line=1, description="Logic issue"),
        ReviewFinding(dimension="security", severity="medium", file="b.ts", line=2, description="Security issue"),
        ReviewFinding(dimension="error_handling", severity="medium", file="c.ts", line=3, description="Error handling issue"),
        ReviewFinding(dimension="performance", severity="medium", file="d.ts", line=4, description="Performance issue"),
        ReviewFinding(dimension="patterns", severity="medium", file="e.ts", line=5, description="Pattern issue"),
        ReviewFinding(dimension="root_cause", severity="medium", file="f.ts", line=6, description="Root cause issue"),
    ]
    result = ReviewResult(findings=findings, summary="6 findings", model="claude-opus-4-7")
    text = format_review_report(result)
    assert "## Logic & Correctness" in text
    assert "## Security" in text
    assert "## Error Handling" in text
    assert "## Performance" in text
    assert "## Pattern Compliance" in text
    assert "## Root Cause Match" in text


def test_format_review_finding_no_line():
    """Finding without line number formats without :None."""
    from services.review.types import ReviewFinding, ReviewResult
    from services.review.report import format_review_report

    result = ReviewResult(
        findings=[ReviewFinding(dimension="logic", severity="medium", file="src/foo.ts", line=None, description="General concern")],
        summary="1 medium",
        model="claude-opus-4-7",
    )
    text = format_review_report(result)
    assert "`src/foo.ts`" in text
    assert ":None" not in text


def test_run_review_parses_findings():
    """run_review parses JSON response with dimension field."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    mock_result = MagicMock()
    mock_result.text = json.dumps({
        "findings": [
            {"dimension": "logic", "severity": "critical", "file": "src/foo.ts", "line": 42, "description": "Null check missing"},
            {"dimension": "patterns", "severity": "low", "file": "src/bar.ts", "line": 5, "description": "Use const"},
        ],
        "summary": "1 critical, 1 low",
    })
    mock_result.model = "claude-opus-4-7"
    mock_result.token_usage = MagicMock()

    agent = AgentClient()
    with patch.object(agent, "run", return_value=mock_result) as mock_run:
        result = run_review(
            "diff content", "diagnosis text", "/tmp/repo",
            reviewers=[Reviewer(agent=agent, model="claude-opus-4-7")],
        )

    mock_run.assert_called_once()
    assert len(result.findings) == 2
    assert result.findings[0].dimension == "logic"
    assert result.findings[0].severity == "critical"
    assert result.findings[0].file == "src/foo.ts"
    assert result.findings[1].dimension == "patterns"
    assert result.summary == "1 critical, 1 low"


def test_run_review_no_findings():
    """run_review handles empty findings."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    mock_result = MagicMock()
    mock_result.text = json.dumps({"findings": [], "summary": "No issues found."})
    mock_result.model = "claude-opus-4-7"
    mock_result.token_usage = MagicMock()

    agent = AgentClient()
    with patch.object(agent, "run", return_value=mock_result):
        result = run_review(
            "diff content", "diagnosis text", "/tmp/repo",
            reviewers=[Reviewer(agent=agent, model="claude-opus-4-7")],
        )

    assert len(result.findings) == 0
    assert result.summary == "No issues found."


def test_run_review_defaults_dimension():
    """Missing dimension defaults to 'logic'."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    mock_result = MagicMock()
    mock_result.text = json.dumps({
        "findings": [{"severity": "medium", "file": "a.ts", "line": 1, "description": "Issue without dimension"}],
        "summary": "1 finding",
    })
    mock_result.model = "claude-opus-4-7"
    mock_result.token_usage = MagicMock()

    agent = AgentClient()
    with patch.object(agent, "run", return_value=mock_result):
        result = run_review(
            "diff", "diag", "/tmp/repo",
            reviewers=[Reviewer(agent=agent, model="claude-opus-4-7")],
        )

    assert result.findings[0].dimension == "logic"


def test_format_review_report_with_model_tags():
    """Findings show [model] tag when model field is set."""
    from services.review.types import ReviewFinding, ReviewResult
    from services.review.report import format_review_report

    result = ReviewResult(
        findings=[
            ReviewFinding(dimension="logic", severity="critical", file="src/foo.ts", line=42, description="Missing null check", model="claude-opus-4-7"),
            ReviewFinding(dimension="logic", severity="high", file="src/bar.ts", line=10, description="Wrong return type", model="gpt-5"),
        ],
        summary="2 issues",
        model="claude-opus-4-7, gpt-5",
    )
    text = format_review_report(result)
    assert "[claude-opus-4-7]" in text
    assert "[gpt-5]" in text


def test_format_review_report_no_model_tags_when_empty():
    """No [model] tag when model field is empty (single-model mode)."""
    from services.review.types import ReviewFinding, ReviewResult
    from services.review.report import format_review_report

    result = ReviewResult(
        findings=[
            ReviewFinding(dimension="logic", severity="critical", file="src/foo.ts", line=42, description="Missing null check"),
        ],
        summary="1 issue",
        model="claude-opus-4-7",
    )
    text = format_review_report(result)
    assert "[" not in text.split("Missing null check")[1].split("\n")[0]


def test_run_review_dual_model():
    """run_review runs two reviewers in parallel and tags findings by model."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    opus_response = MagicMock()
    opus_response.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "critical", "file": "a.ts", "line": 1, "description": "Opus finding"}],
        "summary": "Opus summary",
    })
    opus_response.model = "claude-opus-4-7"
    opus_response.token_usage = MagicMock()

    secondary_response = MagicMock()
    secondary_response.text = json.dumps({
        "findings": [{"dimension": "security", "severity": "high", "file": "b.ts", "line": 2, "description": "GPT finding"}],
        "summary": "GPT summary",
    })
    secondary_response.model = "gpt-5"
    secondary_response.token_usage = MagicMock()

    primary = AgentClient()
    secondary = AgentClient(base_url="http://127.0.0.1:3456")
    with patch.object(primary, "run", return_value=opus_response), \
         patch.object(secondary, "run", return_value=secondary_response):
        result = run_review(
            "diff", "diag", "/tmp/repo",
            reviewers=[
                Reviewer(agent=primary, model="claude-opus-4-7"),
                Reviewer(agent=secondary, model="gpt-5"),
            ],
        )

    assert len(result.findings) == 2
    models = {f.model for f in result.findings}
    assert models == {"claude-opus-4-7", "gpt-5"}
    assert "Opus summary" in result.summary
    assert "GPT summary" in result.summary


def test_run_review_secondary_failure_falls_back():
    """If secondary reviewer fails, result contains only primary findings."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    opus_response = MagicMock()
    opus_response.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "critical", "file": "a.ts", "line": 1, "description": "Opus finding"}],
        "summary": "Opus summary",
    })
    opus_response.model = "claude-opus-4-7"
    opus_response.token_usage = MagicMock()

    primary = AgentClient()
    secondary = AgentClient(base_url="http://127.0.0.1:3456")
    with patch.object(primary, "run", return_value=opus_response), \
         patch.object(secondary, "run", side_effect=RuntimeError("Router not running")):
        result = run_review(
            "diff", "diag", "/tmp/repo",
            reviewers=[
                Reviewer(agent=primary, model="claude-opus-4-7"),
                Reviewer(agent=secondary, model="gpt-5"),
            ],
        )

    assert len(result.findings) == 1
    assert result.findings[0].model == "claude-opus-4-7"
    assert "claude-opus-4-7" in result.model
    assert "gpt-5" not in result.model


def test_run_review_secondary_disabled():
    """When only primary reviewer is provided, only one call happens."""
    from services.agent import AgentClient
    from services.review.reviewer import Reviewer, run_review

    mock_result = MagicMock()
    mock_result.text = json.dumps({
        "findings": [{"dimension": "logic", "severity": "medium", "file": "a.ts", "line": 1, "description": "Issue"}],
        "summary": "Summary",
    })
    mock_result.model = "claude-opus-4-7"
    mock_result.token_usage = MagicMock()

    agent = AgentClient()
    with patch.object(agent, "run", return_value=mock_result) as mock_run:
        result = run_review(
            "diff", "diag", "/tmp/repo",
            reviewers=[Reviewer(agent=agent, model="claude-opus-4-7")],
        )

    mock_run.assert_called_once()
    assert len(result.findings) == 1


def test_combine_summaries_single_model():
    """combine_summaries renders a single model entry as **model:** text."""
    from services.review.report import combine_summaries

    result = combine_summaries({"claude-opus-4-7": "Looks good."})
    assert result == "**claude-opus-4-7:** Looks good."


def test_combine_summaries_multiple_models_preserves_order():
    """Multiple summaries are joined by newlines in insertion order."""
    from services.review.report import combine_summaries

    result = combine_summaries({
        "claude-opus-4-7": "Opus says: fine",
        "gpt-4.1": "GPT says: also fine",
    })
    lines = result.split("\n")
    assert lines == [
        "**claude-opus-4-7:** Opus says: fine",
        "**gpt-4.1:** GPT says: also fine",
    ]


def test_combine_summaries_empty_dict_returns_empty_string():
    """An empty dict produces an empty string (no model labels)."""
    from services.review.report import combine_summaries

    assert combine_summaries({}) == ""
