# slack/adapter.py
"""SlackUI adapter — implements PipelineUI for Slack thread interaction."""

from __future__ import annotations

import logging

from pipeline.ui import Stage
from slack.interactions import parse_approval

logger = logging.getLogger(__name__)

_STAGE_EMOJIS: dict[Stage, str] = {
    Stage.RESOLVE_REPO: "eyes",
    Stage.RESOLVE_BRANCH: "eyes",
    Stage.SENTRY_FETCH: "eyes",
    Stage.DIAGNOSIS: "eyes",
    Stage.APPROVAL: "mag",
    Stage.FIX: "wrench",
    Stage.VERIFICATION: "wrench",
    Stage.REVIEW: "mag_right",
    Stage.GIT_PR: "wrench",
    Stage.CLEANUP: "broom",
}


class SlackUI:
    """Implements PipelineUI protocol for Slack."""

    def __init__(self, client, channel: str, message_ts: str, wait_for_reply):
        self.client = client
        self.channel = channel
        self.message_ts = message_ts
        self.wait_for_reply = wait_for_reply

    def on_stage_start(self, stage: Stage) -> None:
        emoji = _STAGE_EMOJIS.get(stage)
        if emoji:
            self._react(emoji)

    def on_stage_end(self, stage: Stage, duration: float) -> None:
        emoji = _STAGE_EMOJIS.get(stage)
        if emoji:
            self._unreact(emoji)

    def ask_approval(self, summary: str, report_path: str) -> str:
        self.show_message(summary)
        self.upload_file(report_path, "Diagnosis Report")
        for _ in range(3):
            reply = self.wait_for_reply(self.channel, self.message_ts)
            decision = parse_approval(reply["text"])
            if decision is not None:
                return decision
            self.show_message(
                "I didn't understand that. Please reply *fix* to proceed or *skip* to pass."
            )
        return "skip"

    def ask_choice(self, prompt: str, options: list[str], default: str | None = None) -> str:
        bullets = "\n".join(f"• `{option}`" for option in options)
        self.show_message(f"{prompt}\n\n{bullets}")
        reply = self.wait_for_reply(self.channel, self.message_ts)
        return reply["text"]

    def show_message(self, message: str) -> None:
        self.client.chat_postMessage(
            channel=self.channel, thread_ts=self.message_ts, text=message,
        )

    def show_result(self, outcome: str, pr_url: str | None) -> None:
        if outcome == "fixed":
            self._react("white_check_mark")
        elif outcome == "no_changes":
            self._react("warning")
        else:
            self._react("x")

    def show_metrics(self, slack_text: str, report_text: str) -> None:
        self.show_message(slack_text)

    def upload_file(self, path: str, title: str) -> None:
        try:
            self.client.files_upload_v2(
                channel=self.channel,
                thread_ts=self.message_ts,
                file=path,
                title=title,
            )
        except Exception as e:
            logger.warning(f"Failed to upload file {path}: {e}")

    def _react(self, emoji: str) -> None:
        try:
            self.client.reactions_add(
                channel=self.channel, timestamp=self.message_ts, name=emoji,
            )
        except Exception as e:
            logger.warning(f"Failed to add reaction {emoji}: {e}")

    def _unreact(self, emoji: str) -> None:
        try:
            self.client.reactions_remove(
                channel=self.channel, timestamp=self.message_ts, name=emoji,
            )
        except Exception:
            pass
