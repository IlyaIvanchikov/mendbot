"""Pipeline UI Protocol — defines the interface for pipeline-to-user communication."""

from __future__ import annotations

from enum import Enum
from typing import Protocol


class Stage(Enum):
    """Pipeline stages, used for UI progress and metrics timing keys."""

    RESOLVE_REPO = "resolve_repo"
    RESOLVE_BRANCH = "resolve_branch"
    SENTRY_FETCH = "sentry_fetch"
    DIAGNOSIS = "diagnosis"
    APPROVAL = "approval"
    FIX = "fix"
    VERIFICATION = "verification"
    REVIEW = "review"
    GIT_PR = "git_pr"
    CLEANUP = "cleanup"


class PipelineUI(Protocol):
    """Interface for pipeline-to-user communication.

    Any class with these methods satisfies the protocol (structural typing).
    Slack, CLI, Telegram — each implements this differently.
    """

    def on_stage_start(self, stage: Stage) -> None: ...
    def on_stage_end(self, stage: Stage, duration: float) -> None: ...
    def ask_approval(self, summary: str, report_path: str) -> str: ...
    def ask_choice(self, prompt: str, options: list[str], default: str | None = None) -> str: ...
    def show_message(self, message: str) -> None: ...
    def show_result(self, outcome: str, pr_url: str | None) -> None: ...
    def show_metrics(self, slack_text: str, report_text: str) -> None: ...
    def upload_file(self, path: str, title: str) -> None: ...
