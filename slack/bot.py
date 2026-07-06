# slack/bot.py
from __future__ import annotations

import logging
import re
import threading

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from config import AppConfig, load_repos_config, load_branches_config
from pipeline.orchestrator import Orchestrator
from services.jira import parse_ticket_key, fetch_ticket
from slack.adapter import SlackUI
from slack.interactions import ThreadWaiter

logger = logging.getLogger(__name__)

JIRA_URL_RE = re.compile(
    r"<?"
    r"(https?://[a-zA-Z0-9.-]+\.atlassian\.net/browse/[A-Z][A-Z0-9]+-\d+)"
    r">?"
)


def extract_jira_url(text: str) -> str | None:
    """Extracts a Jira URL from Slack message text. Handles Slack's angle-bracket wrapping (<url>)."""
    match = JIRA_URL_RE.search(text)
    return match.group(1) if match else None


def should_process_message(event: dict) -> bool:
    """Returns True if the Slack event is a top-level message containing a Jira URL. Ignores bots and thread replies."""
    if event.get("bot_id"):
        return False
    if event.get("thread_ts") and event.get("thread_ts") != event.get("ts"):
        return False
    text = event.get("text", "")
    return extract_jira_url(text) is not None


def create_app(config: AppConfig) -> tuple[App, Orchestrator]:
    """Sets up the Slack Bolt app with event handlers and returns the app and orchestrator."""
    app = App(token=config.slack_bot_token)

    repos_config = load_repos_config()
    branches_config = load_branches_config()

    thread_waiter = ThreadWaiter()

    def _forward_thread_reply(event: dict, *, strip_mention: bool = False) -> bool:
        """If event is a thread reply, forward to thread_waiter and return True. Otherwise return False."""
        thread_ts = event.get("thread_ts")
        if not thread_ts or thread_ts == event.get("ts"):
            return False
        channel = event.get("channel", "")
        text = event.get("text", "")
        if strip_mention:
            text = re.sub(r"<@[A-Z0-9]+>\s*", "", text).strip()
        user = event.get("user", "")
        logger.info(f"Thread reply received: channel={channel} thread_ts={thread_ts} text={text!r}")
        thread_waiter.receive_reply(channel, thread_ts, text, user)
        return True

    orchestrator = Orchestrator(
        config=config,
        repos_config=repos_config,
        branches_config=branches_config,
    )

    def _process_jira_url(event, client):
        """Shared handler for messages and mentions containing Jira URLs."""
        text = event.get("text", "")
        jira_url = extract_jira_url(text)
        if not jira_url:
            return

        ticket_key = parse_ticket_key(jira_url)
        if not ticket_key:
            return

        channel = event.get("channel", "")
        message_ts = event.get("ts", "")

        def _run_in_thread():
            try:
                logger.info(f"Starting pipeline for {ticket_key}")
                ticket = fetch_ticket(
                    ticket_key,
                    attachments_dir=orchestrator.reports.attachments_dir(ticket_key),
                    jira_email=config.jira_email,
                    jira_api_token=config.jira_api_token,
                )
                logger.info(f"Ticket fetched: {ticket.summary[:60]}")

                ui = SlackUI(
                    client=client,
                    channel=channel,
                    message_ts=message_ts,
                    wait_for_reply=thread_waiter.wait_for_reply,
                )
                orchestrator.run_pipeline(ticket=ticket, ui=ui)
            except Exception as e:
                logger.exception(f"Pipeline failed for {ticket_key}: {type(e).__name__}: {e}")

        t = threading.Thread(target=_run_in_thread, daemon=True, name=f"pipeline-{ticket_key}")
        t.start()

    @app.event("message")
    def handle_message(event, say, client):
        logger.info(f"Message event: subtype={event.get('subtype')} thread_ts={event.get('thread_ts')} ts={event.get('ts')} text={event.get('text', '')[:80]!r}")
        if _forward_thread_reply(event):
            return

        if not should_process_message(event):
            return

        _process_jira_url(event, client)

    @app.event("app_mention")
    def handle_mention(event, say, client):
        """Handle @mentions — only thread replies (top-level messages handled by 'message' event)."""
        if event.get("bot_id"):
            return
        _forward_thread_reply(event, strip_mention=True)

    return app, orchestrator


def start_bot(config: AppConfig) -> None:
    """Starts the Slack bot in Socket Mode (like app.listen() in Express)."""
    app, _orchestrator = create_app(config)
    logger.info("Starting FixBot in Socket Mode...")
    handler = SocketModeHandler(app, config.slack_app_token)
    handler.start()
