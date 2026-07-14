# cli/frontend.py
"""Terminal channel frontend — `python main.py cli <ticket>...`."""

from __future__ import annotations

import argparse
import logging


def register(subparsers) -> None:
    cli = subparsers.add_parser("cli", help="Run the pipeline for Jira tickets from the terminal")
    cli.add_argument(
        "tickets", nargs="+", metavar="TICKET",
        help="Jira URL or bare ticket key (e.g. PROJ-12345)",
    )
    approval = cli.add_mutually_exclusive_group()
    approval.add_argument(
        "--yes", action="store_true",
        help="Auto-approve the fix (skip the fix/skip prompt)",
    )
    approval.add_argument(
        "--diagnose-only", action="store_true",
        help="Stop after diagnosis; never apply a fix",
    )
    cli.add_argument("--verbose", action="store_true", help="Show INFO logs")


def run(args: argparse.Namespace) -> int:
    from cli.adapter import ApprovalMode
    from cli.runner import run_fix
    from config import AppConfig, setup_logging

    # WARNING by default: INFO logs from services would garble rich output
    setup_logging(logging.INFO if args.verbose else logging.WARNING)
    config = AppConfig.from_env()

    if args.yes:
        mode = ApprovalMode.AUTO_FIX
    elif args.diagnose_only:
        mode = ApprovalMode.DIAGNOSE_ONLY
    else:
        mode = ApprovalMode.INTERACTIVE

    return run_fix(config=config, inputs=args.tickets, mode=mode)
