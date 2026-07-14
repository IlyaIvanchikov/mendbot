# cli/runner.py
"""CLI runner — drives the pipeline for tickets passed on the command line."""

from __future__ import annotations

import logging
import re

from rich.console import Console
from rich.table import Table
from rich.text import Text

from cli.adapter import ApprovalMode, CLIUI
from config import AppConfig
from pipeline.orchestrator import Orchestrator
from pipeline.outcomes import FAILURE_OUTCOMES as PIPELINE_FAILURE_OUTCOMES
from services.jira import fetch_ticket, parse_ticket_key, TICKET_KEY_PATTERN

logger = logging.getLogger(__name__)

BARE_KEY_PATTERN = re.compile(rf"^{TICKET_KEY_PATTERN}$")

# Channel-local outcomes (the ticket never reached the pipeline)
FETCH_FAILED = "fetch_failed"
BAD_INPUT = "bad_input"

# Outcomes that make the process exit non-zero: the pipeline's own failure
# set plus the channel-local ones. Deliberate results ("skipped",
# "no_changes") are not failures.
FAILURE_OUTCOMES = (*PIPELINE_FAILURE_OUTCOMES, FETCH_FAILED, BAD_INPUT)


def parse_ticket_input(text: str) -> str | None:
    """Extract a ticket key from a Jira URL or a bare key like PROJ-12345."""
    key = parse_ticket_key(text)
    if key:
        return key
    candidate = text.strip().upper()
    if BARE_KEY_PATTERN.fullmatch(candidate):
        return candidate
    return None


def run_fix(*, config: AppConfig, inputs: list[str], mode: ApprovalMode) -> int:
    """Run the pipeline sequentially for each ticket input. Returns process exit code."""
    console = Console()
    orchestrator = Orchestrator.from_config(config)

    outcomes: list[tuple[str, str]] = []
    for raw in inputs:
        ticket_key = parse_ticket_input(raw)
        if ticket_key is None:
            console.print(Text(f"Not a Jira URL or ticket key: {raw}"), style="red")
            outcomes.append((raw, BAD_INPUT))
            continue

        console.rule(f"[bold]{ticket_key}[/bold]")
        try:
            ticket = fetch_ticket(
                ticket_key,
                attachments_dir=orchestrator.reports.attachments_dir(ticket_key),
                jira_email=config.jira_email,
                jira_api_token=config.jira_api_token,
            )
        except Exception as e:
            logger.exception(f"Failed to fetch {ticket_key}")
            console.print(Text(f"Failed to fetch {ticket_key}: {e}"), style="red")
            outcomes.append((ticket_key, FETCH_FAILED))
            continue

        ui = CLIUI(mode, console=console)
        outcome = orchestrator.run_pipeline(ticket=ticket, ui=ui)
        outcomes.append((ticket_key, outcome))

    _print_summary(console, outcomes)
    failed = any(outcome in FAILURE_OUTCOMES for _, outcome in outcomes)
    return 1 if failed else 0


def _print_summary(console: Console, outcomes: list[tuple[str, str]]) -> None:
    table = Table(title="Summary")
    table.add_column("Ticket")
    table.add_column("Outcome")
    for ticket, outcome in outcomes:
        style = "red" if outcome in FAILURE_OUTCOMES else "green"
        table.add_row(Text(ticket), f"[{style}]{outcome}[/{style}]")
    console.print(table)
