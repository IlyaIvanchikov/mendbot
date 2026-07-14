"""Tests for cli — CLIUI adapter, ticket input parsing, runner, argparse."""

from io import StringIO
from types import SimpleNamespace

import pytest
from rich.console import Console

from main import build_parser
from cli.adapter import ApprovalMode, CLIUI, format_duration
from cli.runner import parse_ticket_input, run_fix
from pipeline.ui import Stage


def make_ui(mode=ApprovalMode.INTERACTIVE, replies=None):
    """CLIUI wired to a capturing console and scripted input. Returns (ui, output_buffer)."""
    buffer = StringIO()
    console = Console(file=buffer, force_terminal=False, width=100)
    scripted = list(replies or [])

    def fake_input(prompt_text):
        return scripted.pop(0)

    ui = CLIUI(mode, console=console, input_fn=fake_input, stdin_is_tty=True)
    return ui, buffer


def test_cliui_satisfies_pipeline_ui_protocol():
    ui, _ = make_ui()
    for method in ["on_stage_start", "on_stage_end", "ask_approval", "ask_choice",
                   "show_message", "show_result", "show_metrics", "upload_file"]:
        assert hasattr(ui, method)


def test_format_duration_minutes_and_seconds():
    assert format_duration(65) == "1m 05s"
    assert format_duration(9.4) == "9s"
    assert format_duration(0) == "0s"


def test_stage_lifecycle_prints_stage_and_duration():
    ui, out = make_ui()
    ui.on_stage_start(Stage.DIAGNOSIS)
    ui.on_stage_end(Stage.DIAGNOSIS, 65.0)
    text = out.getvalue()
    assert "diagnosis" in text
    assert "1m 05s" in text


def test_show_message_tolerates_brackets_and_slack_markup():
    ui, out = make_ui()
    ui.show_message("*PROJ-1*: [weird] `code` [/closing]")
    assert "[weird]" in out.getvalue()


def test_show_result_fixed_includes_pr_url():
    ui, out = make_ui()
    ui.show_result("fixed", "https://github.com/org/repo/pull/1")
    text = out.getvalue()
    assert "Fixed" in text
    assert "https://github.com/org/repo/pull/1" in text


def test_show_result_variants_do_not_crash():
    for outcome in ["no_changes", "skipped", "skipped_not_backend", "error", "future_unknown"]:
        ui, out = make_ui()
        ui.show_result(outcome, None)
        assert out.getvalue().strip()


def test_show_result_tolerates_brackets_in_outcome_and_url():
    ui, out = make_ui()
    ui.show_result("[/weird] outcome", None)
    text = out.getvalue()
    assert "weird" in text

    ui2, out2 = make_ui()
    ui2.show_result("fixed", "https://github.com/org/repo/pull/1?ref=[/x]")
    assert "pull/1" in out2.getvalue()


def test_upload_file_prints_title_and_path():
    ui, out = make_ui()
    ui.upload_file("/tmp/report.md", "Diagnosis Report")
    text = out.getvalue()
    assert "Diagnosis Report" in text
    assert "/tmp/report.md" in text


def test_show_metrics_prints_short_text():
    ui, out = make_ui()
    ui.show_metrics("short summary", "long report")
    assert "short summary" in out.getvalue()


@pytest.fixture
def report_file(tmp_path):
    report = tmp_path / "diagnosis.md"
    report.write_text("# Diagnosis\n\nRoot cause: off-by-one.")
    return str(report)


def test_ask_approval_auto_fix_returns_fix_without_prompting(report_file):
    ui, out = make_ui(mode=ApprovalMode.AUTO_FIX)  # no replies: prompting would IndexError
    assert ui.ask_approval("summary text", report_file) == "fix"
    assert "Root cause" in out.getvalue()


def test_ask_approval_diagnose_only_returns_skip_without_prompting(report_file):
    ui, out = make_ui(mode=ApprovalMode.DIAGNOSE_ONLY)
    assert ui.ask_approval("summary text", report_file) == "skip"


def test_ask_approval_interactive_accepts_fix(report_file):
    ui, _ = make_ui(replies=["fix"])
    assert ui.ask_approval("summary", report_file) == "fix"


def test_ask_approval_interactive_retries_until_valid(report_file):
    ui, out = make_ui(replies=["what?", "skip"])
    assert ui.ask_approval("summary", report_file) == "skip"
    assert "fix" in out.getvalue()  # re-prompt hint printed


def test_ask_approval_prints_report_path(report_file):
    ui, out = make_ui(mode=ApprovalMode.AUTO_FIX)
    ui.ask_approval("summary", report_file)
    assert report_file in out.getvalue()


def test_ask_approval_survives_missing_report(tmp_path):
    ui, out = make_ui(mode=ApprovalMode.AUTO_FIX)
    assert ui.ask_approval("summary", str(tmp_path / "nope.md")) == "fix"
    assert "Could not read report" in out.getvalue()


def test_ask_approval_survives_bracket_bearing_missing_report(tmp_path):
    ui, out = make_ui(mode=ApprovalMode.AUTO_FIX)
    weird = str(tmp_path / "report[/bold].md")
    assert ui.ask_approval("summary", weird) == "fix"
    assert "Could not read report" in out.getvalue()


def test_ask_choice_by_number():
    ui, _ = make_ui(replies=["2"])
    assert ui.ask_choice("Pick a repo", ["alpha", "beta"]) == "beta"


def test_ask_choice_free_text_passthrough():
    ui, _ = make_ui(replies=["gamma"])
    assert ui.ask_choice("Pick a repo", ["alpha", "beta"]) == "gamma"


def test_ask_choice_out_of_range_number_is_passed_through():
    ui, _ = make_ui(replies=["9"])
    assert ui.ask_choice("Pick a repo", ["alpha", "beta"]) == "9"


def test_prompt_without_tty_raises_clear_error(report_file):
    ui = CLIUI(
        ApprovalMode.INTERACTIVE,
        console=Console(file=StringIO(), force_terminal=False),
        stdin_is_tty=False,
    )
    with pytest.raises(RuntimeError, match="not a TTY"):
        ui.ask_choice("Pick", ["a", "b"])
    with pytest.raises(RuntimeError, match="not a TTY"):
        ui.ask_approval("summary", report_file)


def test_ask_choice_works_without_tty_check_in_auto_mode_still_prompts():
    """--yes only auto-answers approval; ask_choice still requires a TTY."""
    ui = CLIUI(
        ApprovalMode.AUTO_FIX,
        console=Console(file=StringIO(), force_terminal=False),
        stdin_is_tty=False,
    )
    with pytest.raises(RuntimeError, match="not a TTY"):
        ui.ask_choice("Pick", ["a", "b"])


def test_parse_ticket_input_full_url():
    assert parse_ticket_input("https://evaai.atlassian.net/browse/PROJ-12345") == "PROJ-12345"


def test_parse_ticket_input_bare_key_any_case():
    assert parse_ticket_input("PROJ-12345") == "PROJ-12345"
    assert parse_ticket_input("proj-12345") == "PROJ-12345"
    assert parse_ticket_input("  proj-7  ") == "PROJ-7"


def test_parse_ticket_input_rejects_garbage():
    assert parse_ticket_input("not a ticket") is None
    assert parse_ticket_input("DEV-") is None
    assert parse_ticket_input("12345") is None


class FakeOrchestrator:
    def __init__(self, outcomes):
        self._outcomes = outcomes
        self.ran = []
        self.reports = SimpleNamespace(attachments_dir=lambda key: f"/tmp/{key}/attachments")

    def run_pipeline(self, ticket, ui):
        self.ran.append(ticket.key)
        return self._outcomes[ticket.key]


@pytest.fixture
def runner_env(monkeypatch):
    """Patch runner collaborators; returns dict to tweak per-test."""
    from services.jira import JiraTicket

    env = {"outcomes": {}, "fetch_fails": set(), "orchestrator": None}

    def fake_fetch(key, attachments_dir=None, jira_email=None, jira_api_token=None):
        if key in env["fetch_fails"]:
            raise RuntimeError("jira down")
        return JiraTicket(
            key=key, summary="s", description="d", fix_version=None,
            sentry_info=None, is_backend=True, comments="",
        )

    class FakeOrchestratorFactory:
        @staticmethod
        def from_config(config):
            orchestrator = FakeOrchestrator(env["outcomes"])
            env["orchestrator"] = orchestrator
            return orchestrator

    monkeypatch.setattr("cli.runner.fetch_ticket", fake_fetch)
    monkeypatch.setattr("cli.runner.Orchestrator", FakeOrchestratorFactory)
    monkeypatch.setattr("cli.runner.CLIUI", lambda mode, console=None: object())
    return env


def _fake_config():
    from unittest.mock import MagicMock
    config = MagicMock()
    config.jira_email = "e@x.com"
    config.jira_api_token = "t"
    return config


def test_run_fix_all_ok_exit_zero(runner_env):
    runner_env["outcomes"] = {"PROJ-1": "fixed", "PROJ-2": "skipped"}
    code = run_fix(config=_fake_config(), inputs=["PROJ-1", "proj-2"], mode=ApprovalMode.AUTO_FIX)
    assert code == 0


def test_run_fix_pipeline_error_exit_one(runner_env):
    runner_env["outcomes"] = {"PROJ-1": "error"}
    assert run_fix(config=_fake_config(), inputs=["PROJ-1"], mode=ApprovalMode.AUTO_FIX) == 1


def test_run_fix_bad_input_continues_and_exit_one(runner_env):
    runner_env["outcomes"] = {"PROJ-2": "fixed"}
    code = run_fix(config=_fake_config(), inputs=["garbage", "PROJ-2"], mode=ApprovalMode.AUTO_FIX)
    assert code == 1
    assert runner_env["orchestrator"].ran == ["PROJ-2"]


def test_run_fix_fetch_failure_continues_and_exit_one(runner_env):
    runner_env["outcomes"] = {"PROJ-2": "fixed"}
    runner_env["fetch_fails"] = {"PROJ-1"}
    code = run_fix(config=_fake_config(), inputs=["PROJ-1", "PROJ-2"], mode=ApprovalMode.AUTO_FIX)
    assert code == 1
    assert runner_env["orchestrator"].ran == ["PROJ-2"]


def test_summary_table_tolerates_bracket_bearing_bad_input(runner_env):
    runner_env["outcomes"] = {}
    code = run_fix(config=_fake_config(), inputs=["[/x] garbage"], mode=ApprovalMode.AUTO_FIX)
    assert code == 1


def test_no_subcommand_defaults_to_slack():
    from main import DEFAULT_CHANNEL

    args = build_parser().parse_args([])
    assert args.channel is None  # main() maps None -> DEFAULT_CHANNEL
    assert DEFAULT_CHANNEL == "slack"


def test_slack_subcommand():
    assert build_parser().parse_args(["slack"]).channel == "slack"


def test_frontends_registry_is_complete():
    from main import DEFAULT_CHANNEL, FRONTENDS

    assert DEFAULT_CHANNEL in FRONTENDS
    for frontend in FRONTENDS.values():
        assert callable(frontend.register)
        assert callable(frontend.run)


def test_cli_parses_tickets_and_defaults():
    args = build_parser().parse_args(["cli", "PROJ-1", "https://x.atlassian.net/browse/PROJ-2"])
    assert args.channel == "cli"
    assert args.tickets == ["PROJ-1", "https://x.atlassian.net/browse/PROJ-2"]
    assert args.yes is False
    assert args.diagnose_only is False
    assert args.verbose is False


def test_cli_flags():
    args = build_parser().parse_args(["cli", "PROJ-1", "--yes", "--verbose"])
    assert args.yes is True
    assert args.verbose is True


def test_cli_requires_at_least_one_ticket():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["cli"])


def test_yes_and_diagnose_only_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["cli", "PROJ-1", "--yes", "--diagnose-only"])


def test_ask_choice_default_auto_answered_in_auto_fix_mode():
    ui, out = make_ui(mode=ApprovalMode.AUTO_FIX)  # no replies: prompting would IndexError
    assert ui.ask_choice("Remove worktrees?", ["yes", "no"], default="no") == "no"
    assert "default" in out.getvalue()


def test_ask_choice_default_auto_answered_without_tty():
    ui = CLIUI(
        ApprovalMode.INTERACTIVE,
        console=Console(file=StringIO(), force_terminal=False),
        stdin_is_tty=False,
    )
    assert ui.ask_choice("Remove worktrees?", ["yes", "no"], default="no") == "no"


def test_ask_choice_empty_answer_takes_default():
    ui, _ = make_ui(replies=[""])
    assert ui.ask_choice("Remove worktrees?", ["yes", "no"], default="no") == "no"


def test_ask_choice_without_default_still_prompts_in_auto_fix_mode():
    ui, _ = make_ui(mode=ApprovalMode.AUTO_FIX, replies=["2"])
    assert ui.ask_choice("Pick a repo", ["alpha", "beta"]) == "beta"


def test_failure_outcomes_extend_pipeline_vocabulary():
    from cli.runner import BAD_INPUT, FAILURE_OUTCOMES, FETCH_FAILED
    from pipeline.outcomes import ERROR, SKIPPED

    assert ERROR in FAILURE_OUTCOMES
    assert BAD_INPUT in FAILURE_OUTCOMES
    assert FETCH_FAILED in FAILURE_OUTCOMES
    assert SKIPPED not in FAILURE_OUTCOMES
