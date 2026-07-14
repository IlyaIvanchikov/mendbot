# slack/frontend.py
"""Slack channel frontend — `python main.py slack` (the default channel)."""

from __future__ import annotations

import argparse
import logging
import sys


def register(subparsers) -> None:
    subparsers.add_parser("slack", help="Start the Slack bot (default when no channel given)")


def run(args: argparse.Namespace) -> int:
    from config import AppConfig, setup_logging
    from slack.bot import start_bot

    setup_logging(logging.INFO)
    config = AppConfig.from_env()

    if not config.slack_bot_token or not config.slack_app_token:
        print(
            "The slack channel needs SLACK_BOT_TOKEN and SLACK_APP_TOKEN in the "
            "environment (.env). The cli channel works without them.",
            file=sys.stderr,
        )
        return 1

    print()
    print("=== FixBot — Auto-Fix Bug Pipeline ===")
    print(f"  Repos path: {config.repos_base_path}")
    print(f"  Jira: {config.jira_base_url}")
    print(f"  Sentry: {config.sentry_base_url}")
    print(f"  GitHub org: {config.github_org}")
    print()
    print("  Post a Jira URL in the channel to start the pipeline.")
    print("  Press Ctrl+C to stop.")
    print()

    start_bot(config)
    return 0
