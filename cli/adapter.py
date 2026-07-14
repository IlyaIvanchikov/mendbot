# cli/adapter.py
"""CLIUI adapter — implements PipelineUI for terminal interaction via rich."""

from __future__ import annotations

import sys
from collections.abc import Callable
from enum import Enum
from typing import assert_never

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

from pipeline import outcomes
from pipeline.ui import Stage
from slack.interactions import parse_approval


class ApprovalMode(Enum):
    """How the fix/skip approval gate behaves in the terminal."""

    INTERACTIVE = "interactive"
    AUTO_FIX = "auto_fix"          # --yes
    DIAGNOSE_ONLY = "diagnose_only"  # --diagnose-only


def format_duration(seconds: float) -> str:
    """65.0 -> '1m 05s', 9.4 -> '9s'."""
    minutes, secs = divmod(int(seconds), 60)
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


class CLIUI:
    """Implements PipelineUI protocol for the terminal."""

    def __init__(
        self,
        mode: ApprovalMode = ApprovalMode.INTERACTIVE,
        *,
        console: Console | None = None,
        input_fn: Callable[[str], str] = input,
        stdin_is_tty: bool | None = None,
    ):
        self.mode = mode
        self.console = console or Console()
        self.input_fn = input_fn
        self.stdin_is_tty = stdin_is_tty if stdin_is_tty is not None else sys.stdin.isatty()
        self._status = None

    # -- stage progress

    def on_stage_start(self, stage: Stage) -> None:
        self._stop_status()
        self._status = self.console.status(f"[bold]{stage.value}[/bold]...")
        self._status.start()

    def on_stage_end(self, stage: Stage, duration: float) -> None:
        self._stop_status()
        self.console.print(f"[green]✔[/green] {stage.value} ({format_duration(duration)})")

    # -- interaction (completed in Task 2)

    def ask_approval(self, summary: str, report_path: str) -> str:
        self._stop_status()
        self.console.print(summary, markup=False)
        self._print_report(report_path)

        if self.mode is ApprovalMode.AUTO_FIX:
            self.console.print("[yellow]--yes: auto-approving fix[/yellow]")
            return "fix"
        if self.mode is ApprovalMode.DIAGNOSE_ONLY:
            self.console.print("[yellow]--diagnose-only: skipping fix[/yellow]")
            return "skip"
        if self.mode is ApprovalMode.INTERACTIVE:
            while True:
                decision = parse_approval(self._prompt("Proceed with fix? [fix/skip]: "))
                if decision is not None:
                    return decision
                self.console.print("Please answer 'fix' or 'skip'.")
        assert_never(self.mode)

    def ask_choice(self, prompt: str, options: list[str], default: str | None = None) -> str:
        self._stop_status()
        self.console.print(prompt, markup=False)
        # Unattended runs (--yes, or no TTY) take the caller's safe default when one exists
        if default is not None and (self.mode is ApprovalMode.AUTO_FIX or not self.stdin_is_tty):
            self.console.print(f"Auto-answering with default: {default}", markup=False)
            return default
        for i, option in enumerate(options, 1):
            self.console.print(f"  {i}. {option}", markup=False)
        hint = f" [default: {default}]" if default is not None else ""
        answer = self._prompt(f"Choose (number or text){hint}: ").strip()
        if not answer and default is not None:
            return default
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]
        return answer

    # -- output

    def show_message(self, message: str) -> None:
        self.console.print(message, markup=False)

    def show_result(self, outcome: str, pr_url: str | None) -> None:
        self._stop_status()
        if outcome == outcomes.FIXED:
            body = "✅ Fixed" + (f" — {pr_url}" if pr_url else "")
            self.console.print(Panel(Text(body), style="green"))
        elif outcome == outcomes.NO_CHANGES:
            self.console.print(Panel(Text("⚠ Fix produced no changes"), style="yellow"))
        elif outcome in (outcomes.SKIPPED, outcomes.SKIPPED_NOT_BACKEND):
            self.console.print(Panel(Text("⏭ Skipped"), style="yellow"))
        else:
            # outcome strings are open in the protocol; anything unknown is an error
            self.console.print(Panel(Text(f"❌ {outcome}"), style="red"))

    def show_metrics(self, summary_text: str, report_text: str) -> None:
        self.console.print(summary_text, markup=False)

    def upload_file(self, path: str, title: str) -> None:
        self.console.print(f"\U0001f4c4 {title}: {path}", markup=False)

    # -- helpers

    def _prompt(self, message: str) -> str:
        if not self.stdin_is_tty:
            raise RuntimeError(
                f"Interactive prompt needed ({message!r}) but stdin is not a TTY. "
                "Run from a terminal, or use --yes / --diagnose-only."
            )
        return self.input_fn(message)

    def _print_report(self, report_path: str) -> None:
        try:
            with open(report_path, encoding="utf-8") as f:
                content = f.read()
        except OSError as e:
            self.console.print(Text(f"Could not read report {report_path}: {e}"), style="red")
            return
        self.console.print(Panel(Markdown(content), title="Diagnosis Report"))
        self.console.print(f"\U0001f4c4 Report: {report_path}", markup=False)

    def _stop_status(self) -> None:
        if self._status is not None:
            self._status.stop()
            self._status = None
