"""Pipeline stages — each Stage knows how to configure the agent CLI for its kind of work.

State-pattern hierarchy: a Stage subclass owns its system prompt and any extra CLI flags
the stage needs. AgentClient asks the stage for its CLI args and passes them through to
`claude` — no branching on stage names.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod


_EMPTY_MCP_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "empty_mcp_config.json")


class Stage(ABC):
    """A pipeline stage — controls how the agent CLI is invoked for this kind of work.

    Subclasses MUST implement `name` and `system_prompt`. The default `cli_args`
    emits just `--system-prompt <text>`; override it to add stage-specific flags.
    """

    @abstractmethod
    def name(self) -> str:
        """Stable string identifier — used as a registry key."""

    @abstractmethod
    def system_prompt(self) -> str:
        """The `--system-prompt` text passed to the claude CLI."""

    def cli_args(self) -> list[str]:
        """CLI flags this stage adds to the `claude` invocation."""
        return ["--system-prompt", self.system_prompt()]


class DiagnosisStage(Stage):
    def name(self) -> str:
        return "diagnosis"

    def system_prompt(self) -> str:
        return (
            "You are a senior backend engineer performing root cause analysis "
            "of a production bug. Read code carefully before reasoning. "
            "Never speculate about code you have not opened."
        )


class FixStage(Stage):
    def name(self) -> str:
        return "fix"

    def system_prompt(self) -> str:
        return (
            "You are a senior backend engineer fixing a production bug. "
            "Make the smallest possible change. Match the existing code style exactly."
        )


class TypeCheckFixStage(Stage):
    def name(self) -> str:
        return "type_check_fix"

    def system_prompt(self) -> str:
        return (
            "You are a senior backend engineer fixing type errors after a bug fix. "
            "Preserve the bug fix. Only fix the listed type errors, nothing else."
        )


class ReviewStage(Stage):
    def name(self) -> str:
        return "review"

    def system_prompt(self) -> str:
        return (
            "You are a senior code reviewer examining an AI-generated bug fix. "
            "Focus on correctness, edge cases, and whether the fix addresses "
            "the root cause without introducing new issues."
        )

    def cli_args(self) -> list[str]:
        # Review doesn't use MCP tools — disable so the request stays under
        # OpenAI's 128-tool cap when routed through claude-code-router.
        return [
            *super().cli_args(),
            "--strict-mcp-config",
            "--mcp-config", _EMPTY_MCP_CONFIG_PATH,
        ]


STAGES: dict[str, Stage] = {
    s.name(): s for s in [
        DiagnosisStage(),
        FixStage(),
        TypeCheckFixStage(),
        ReviewStage(),
    ]
}
