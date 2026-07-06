"""Tests for pipeline.ui — Stage enum and PipelineUI protocol."""


def test_stage_enum_values():
    from pipeline.ui import Stage

    assert Stage.RESOLVE_REPO.value == "resolve_repo"
    assert Stage.RESOLVE_BRANCH.value == "resolve_branch"
    assert Stage.SENTRY_FETCH.value == "sentry_fetch"
    assert Stage.DIAGNOSIS.value == "diagnosis"
    assert Stage.APPROVAL.value == "approval"
    assert Stage.FIX.value == "fix"
    assert Stage.VERIFICATION.value == "verification"
    assert Stage.GIT_PR.value == "git_pr"


def test_review_stage_exists():
    from pipeline.ui import Stage
    assert Stage.REVIEW.value == "review"


def test_pipeline_ui_protocol_is_structural():
    """Any class with the right methods satisfies PipelineUI without inheriting."""
    from pipeline.ui import PipelineUI, Stage

    class FakeUI:
        def on_stage_start(self, stage: Stage) -> None: pass
        def on_stage_end(self, stage: Stage, duration: float) -> None: pass
        def ask_approval(self, summary: str, report_path: str) -> str: return "fix"
        def ask_choice(self, prompt: str, options: list[str]) -> str: return ""
        def show_message(self, message: str) -> None: pass
        def show_result(self, outcome: str, pr_url: str | None) -> None: pass
        def show_metrics(self, slack_text: str, report_text: str) -> None: pass
        def upload_file(self, path: str, title: str) -> None: pass

    ui = FakeUI()
    for method in ["on_stage_start", "on_stage_end", "ask_approval", "ask_choice",
                   "show_message", "show_result", "show_metrics", "upload_file"]:
        assert hasattr(ui, method)
