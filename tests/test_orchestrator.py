# tests/test_orchestrator.py
import pytest
from unittest.mock import MagicMock


@pytest.fixture
def mock_config():
    from config import AppConfig

    return AppConfig(
        slack_bot_token="xoxb-test",
        slack_app_token="xapp-test",
        repos_base_path="/tmp/repos",
        github_org="TestOrg",
        jira_base_url="https://test.atlassian.net",
        jira_email="test@example.com",
        jira_api_token="test-token",
        sentry_base_url="https://sentry.test.com",
        sentry_auth_token="test-token",
        sentry_org="test-org",
    )


@pytest.fixture
def repos_config():
    return {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
    }


@pytest.fixture
def branches_config():
    return {
        "default": {"8.2": "develop", "8.1.1": "stage"},
        "overrides": {},
    }


@pytest.fixture
def mock_ui():
    """A mock PipelineUI -- all methods are MagicMock."""
    return MagicMock()


def test_orchestrator_rejects_frontend_ticket(mock_config, repos_config, branches_config, mock_ui):
    from pipeline.orchestrator import Orchestrator
    from services.jira import JiraTicket

    orch = Orchestrator(
        config=mock_config,
        repos_config=repos_config,
        branches_config=branches_config,
    )

    ticket = JiraTicket(
        key="PROJ-100",
        summary="Fix UI layout (Front-End)",
        description="",
        fix_version="v8.2",
        comments="",
        sentry_info=None,
        is_backend=False,
    )

    result = orch.run_pipeline(ticket=ticket, ui=mock_ui)
    assert result == "skipped_not_backend"
    mock_ui.show_message.assert_called_once()
    mock_ui.show_result.assert_called_once_with("skipped_not_backend", None)


def test_orchestrator_has_report_manager(mock_config, repos_config, branches_config):
    from pipeline.orchestrator import Orchestrator

    orch = Orchestrator(
        config=mock_config,
        repos_config=repos_config,
        branches_config=branches_config,
    )
    assert hasattr(orch, "reports")
    assert orch.reports is not None


from unittest.mock import patch, call
from pipeline.metrics import ClaudeResult, TokenUsage


def _mock_claude_result(text="ok"):
    return ClaudeResult(text=text, token_usage=TokenUsage(), model="claude-sonnet-4-6")


import contextlib


@contextlib.contextmanager
def _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, ticket, diagnosis_text):
    """Shared context manager for orchestrator pipeline tests.

    Patches all external dependencies. Yields a dict of mocks for per-test customization.
    """
    from pipeline.orchestrator import Orchestrator

    orch = Orchestrator(config=mock_config, repos_config=repos_config, branches_config=branches_config)

    mocks = {}
    with contextlib.ExitStack() as stack:
        e = stack.enter_context
        m_resolve = e(patch("pipeline.orchestrator.resolve_repo", return_value=list(repos_config.values())[0]["repo"]))
        m_sentry = e(patch("pipeline.orchestrator.sentry_service"))
        m_bdp = e(patch("pipeline.orchestrator.build_diagnosis_prompt"))
        m_pdo = e(patch("pipeline.orchestrator.parse_diagnosis_output"))
        m_es = e(patch("pipeline.orchestrator._extract_sections"))
        m_par = e(patch("pipeline.orchestrator.parse_affected_repos"))
        m_bfp = e(patch("pipeline.orchestrator.build_fix_prompt"))
        m_agent = e(patch.object(orch, "agent"))
        m_wt = e(patch("pipeline.orchestrator.create_worktree", return_value="/tmp/wt"))
        m_rm_wt = e(patch("pipeline.orchestrator.remove_worktree"))
        m_rgs = e(patch("pipeline.orchestrator.run_git_sync", return_value=(0, "abc123 fix\n", "")))
        m_push = e(patch("pipeline.orchestrator.push_branch"))
        m_pr = e(patch("pipeline.orchestrator.create_pr", return_value="http://pr1"))
        m_upb = e(patch("pipeline.orchestrator.update_pr_body"))
        m_drb = e(patch("pipeline.orchestrator.delete_remote_branch"))
        m_vf = e(patch("pipeline.orchestrator.verify_fix", return_value={"lint": "passed"}))
        e(patch.object(orch.reports, "save_ticket_info"))
        e(patch.object(orch.reports, "save_sentry_context"))
        e(patch.object(orch.reports, "save_diagnosis"))
        e(patch.object(orch.reports, "save_fix_summary"))
        m_save_result = e(patch.object(orch.reports, "save_result"))
        e(patch.object(orch.reports, "save_metrics"))
        e(patch.object(orch.reports, "get_diagnosis_path", return_value="/tmp/diag.md"))
        e(patch.object(orch.reports, "get_fix_summary_path", return_value="/tmp/fix.md"))
        e(patch("os.path.isdir", return_value=True))

        m_sentry.fetch_issue_sync.return_value = {}
        m_sentry.format_sentry_context.return_value = "sentry context"

        m_bdp.return_value = "diagnosis prompt"
        m_agent.run.return_value = _mock_claude_result(diagnosis_text)
        m_pdo.return_value = diagnosis_text
        m_es.return_value = {"Root Cause": "Test", "Risk": "Low"}
        m_par.return_value = [list(repos_config.values())[0]["repo"]]
        m_bfp.return_value = "fix prompt"

        # Backward-compat proxy: tests reach into mocks["claude_code"].run_claude_code_sync
        # and mocks["claude_code"].parse_affected_repos. Map those onto the new mocks.
        m_cc = MagicMock()
        m_cc.run_claude_code_sync = m_agent.run
        m_cc.parse_affected_repos = m_par
        m_cc.build_diagnosis_prompt = m_bdp
        m_cc.parse_diagnosis_output = m_pdo
        m_cc._extract_sections = m_es
        m_cc.build_fix_prompt = m_bfp

        mocks.update({
            "resolve_repo": m_resolve, "sentry": m_sentry, "claude_code": m_cc,
            "agent": m_agent,
            "create_worktree": m_wt, "remove_worktree": m_rm_wt,
            "run_git_sync": m_rgs, "push_branch": m_push,
            "create_pr": m_pr, "update_pr_body": m_upb,
            "delete_remote_branch": m_drb, "verify_fix": m_vf,
            "save_result": m_save_result, "orchestrator": orch,
        })
        yield mocks


@pytest.fixture
def backend_ticket():
    from services.jira import JiraTicket
    return JiraTicket(
        key="PROJ-100", summary="Fix crash (Back-End)", description="",
        fix_version="v8.2", sentry_info={"project_name": "BILLING-SERVICE", "url": "http://s", "issue_id": "1"},
        is_backend=True, comments="",
    )


def test_orchestrator_single_repo_happy_path(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """Single-repo: diagnosis → approval → fix → PR created."""
    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    diagnosis = "## Root Cause\nNull pointer\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "fixed"
    mocks["create_pr"].assert_called_once()


def test_orchestrator_multi_repo_all_succeed(mock_config, branches_config, mock_ui, backend_ticket):
    """Multi-repo: both fixes succeed → two PRs created."""
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API": {"repo": "payment-api", "lang": "typescript"},
    }
    diagnosis_text = (
        "## Root Cause\nEvent schema mismatch\n\n"
        "## Affected Repos\n"
        "- billing-service: Fix handler\n"
        "- payment-api: Fix publisher\n\n"
        "## Risk\nLow"
    )

    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, diagnosis_text) as mocks:
        mocks["claude_code"].parse_affected_repos.return_value = ["billing-service", "payment-api"]
        mocks["create_pr"].side_effect = ["http://pr1", "http://pr2"]
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "fixed"
    assert mocks["create_pr"].call_count == 2


def test_orchestrator_user_skips(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """User replies 'skip' → pipeline returns 'skipped', no worktree created."""
    mock_ui.ask_approval.return_value = "skip"

    diagnosis = "## Root Cause\nSomething\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "skipped"
    mocks["create_worktree"].assert_not_called()


def test_orchestrator_no_changes(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """Fix produces no diff → no commits beyond base → 'no_changes'."""
    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    diagnosis = "## Root Cause\nMinor issue\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        # git log returns empty → no commits beyond base → no_changes
        mocks["run_git_sync"].return_value = (0, "", "")
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "no_changes"
    mocks["create_pr"].assert_not_called()


def test_orchestrator_diagnosis_error(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """Claude Code fails during diagnosis → run_pipeline catches and returns 'error'."""
    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, "") as mocks:
        mocks["claude_code"].run_claude_code_sync.side_effect = RuntimeError("Claude Code failed")
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "error"
    mocks["save_result"].assert_called_once()
    assert "error" in str(mocks["save_result"].call_args)


def test_orchestrator_sentry_fetch_failure(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """Sentry service throws → pipeline continues with placeholder context."""
    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    diagnosis = "## Root Cause\nTest\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        mocks["sentry"].fetch_issue_sync.side_effect = Exception("Sentry down")
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "fixed"


MULTI_REPOS_CONFIG = {
    "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
    "PAYMENT-API": {"repo": "payment-api", "lang": "typescript"},
}


# Spec: multi-repo-fix — "if any fix fails, no PRs are created"
def test_orchestrator_multi_repo_one_fails_rollback(mock_config, branches_config, mock_ui, backend_ticket):
    """Multi-repo: second fix throws → all worktrees removed, no PRs, outcome 'error'."""
    mock_ui.ask_approval.return_value = "fix"

    diagnosis = (
        "## Root Cause\nEvent mismatch\n\n"
        "## Affected Repos\n- billing-service: Fix handler\n- payment-api: Fix publisher\n\n"
        "## Risk\nLow"
    )

    with _orchestrator_pipeline(mock_config, MULTI_REPOS_CONFIG, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        mocks["claude_code"].parse_affected_repos.return_value = ["billing-service", "payment-api"]
        # Make create_worktree succeed for first repo, fail for second
        wt_call_count = [0]
        def worktree_side_effect(*args, **kwargs):
            wt_call_count[0] += 1
            if wt_call_count[0] >= 2:
                raise RuntimeError("Fix failed for emb")
            return "/tmp/wt"
        mocks["create_worktree"].side_effect = worktree_side_effect

        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "error"
    mocks["create_pr"].assert_not_called()


# Spec: multi-repo-fix — "only non-primary repo needs fix"
def test_orchestrator_multi_repo_only_secondary(mock_config, branches_config, mock_ui, backend_ticket):
    """Sentry target is billing-service but only payment-api needs fix."""
    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    diagnosis = "## Root Cause\nBug in emb\n\n## Affected Repos\n- payment-api: Fix it\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, MULTI_REPOS_CONFIG, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        mocks["claude_code"].parse_affected_repos.return_value = ["payment-api"]
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "fixed"
    # Only one PR created (for emb, not billing-service)
    mocks["create_pr"].assert_called_once()


def test_orchestrator_secondary_repo_uses_branch_override(mock_config, branches_config, mock_ui, backend_ticket):
    """Regression PROJ-33129: when only a secondary repo needs fix, its branch override
    must be used (e.g. payment-api uses v8.2.x, not stage)."""
    mock_ui.ask_approval.return_value = "fix"
    mock_ui.ask_choice.return_value = "yes"

    branches_config_with_override = {
        "default": {"8.2": "stage"},
        "overrides": {"payment-api": {"8.2": "v8.2.x"}},
    }

    diagnosis = "## Root Cause\nBug in emb\n\n## Affected Repos\n- payment-api: Fix it\n\n## Risk\nLow"

    with _orchestrator_pipeline(mock_config, MULTI_REPOS_CONFIG, branches_config_with_override, mock_ui, backend_ticket, diagnosis) as mocks:
        mocks["claude_code"].parse_affected_repos.return_value = ["payment-api"]
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "fixed"
    # Verify create_worktree was called with v8.2.x, not stage
    wt_call = mocks["create_worktree"].call_args
    assert wt_call[0][1] == "v8.2.x", f"Expected base branch 'v8.2.x', got '{wt_call[0][1]}'"


def test_orchestrator_saves_failure_context_on_error(mock_config, repos_config, branches_config, mock_ui, backend_ticket):
    """Pipeline error saves failure-context.json via ReportManager."""
    with _orchestrator_pipeline(mock_config, repos_config, branches_config, mock_ui, backend_ticket, "") as mocks:
        mock_save_fc = MagicMock()
        mocks["orchestrator"].reports.save_failure_context = mock_save_fc
        mocks["claude_code"].run_claude_code_sync.side_effect = RuntimeError("Claude Code failed")
        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "error"
    mock_save_fc.assert_called_once()
    call_kwargs = mock_save_fc.call_args
    assert call_kwargs[1]["ticket_key"] == "PROJ-100" or call_kwargs[0][0] == "PROJ-100"


def test_review_stage_is_importable():
    """Review service can be imported by orchestrator."""
    from services import review as review_service
    assert hasattr(review_service, "run_review")
    assert hasattr(review_service, "format_review_report")


def test_orchestrator_multi_repo_failure_saves_context(mock_config, branches_config, mock_ui, backend_ticket):
    """Multi-repo partial failure saves failure context with affected repos info."""
    diagnosis = (
        "## Root Cause\nEvent mismatch\n\n"
        "## Affected Repos\n- billing-service: Fix handler\n- payment-api: Fix publisher\n\n"
        "## Risk\nLow"
    )

    with _orchestrator_pipeline(mock_config, MULTI_REPOS_CONFIG, branches_config, mock_ui, backend_ticket, diagnosis) as mocks:
        mock_save_fc = MagicMock()
        mocks["orchestrator"].reports.save_failure_context = mock_save_fc
        mocks["claude_code"].parse_affected_repos.return_value = ["billing-service", "payment-api"]
        mock_ui.ask_approval.return_value = "fix"

        wt_call_count = [0]
        def worktree_side_effect(*args, **kwargs):
            wt_call_count[0] += 1
            if wt_call_count[0] >= 2:
                raise RuntimeError("Fix failed for emb")
            return "/tmp/wt"
        mocks["create_worktree"].side_effect = worktree_side_effect

        result = mocks["orchestrator"].run_pipeline(ticket=backend_ticket, ui=mock_ui)

    assert result == "error"
    mock_save_fc.assert_called_once()
