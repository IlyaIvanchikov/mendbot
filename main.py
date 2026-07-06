# main.py
import logging

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

from config import AppConfig
from slack.bot import start_bot


def main():
    """Entry point: loads .env config and starts the Slack bot."""
    config = AppConfig.from_env()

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


if __name__ == "__main__":
    main()
