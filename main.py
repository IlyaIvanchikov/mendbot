# main.py
import argparse
import sys

from dotenv import load_dotenv

load_dotenv()

from cli import frontend as cli_frontend
from slack import frontend as slack_frontend

# Channel registry. To add a channel (telegram, discord, ...): create
# <channel>/frontend.py exposing register(subparsers) and run(args) -> int,
# then add one entry here. Nothing else in main.py changes.
FRONTENDS = {
    "slack": slack_frontend,
    "cli": cli_frontend,
}
DEFAULT_CHANNEL = "slack"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-fix-bugs",
        description="Auto-fix bug pipeline: Jira -> Sentry -> Claude Code -> PR",
    )
    subparsers = parser.add_subparsers(dest="channel")
    for frontend in FRONTENDS.values():
        frontend.register(subparsers)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    channel = args.channel or DEFAULT_CHANNEL
    try:
        sys.exit(FRONTENDS[channel].run(args))
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(130)


if __name__ == "__main__":
    main()
