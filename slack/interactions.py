# slack/interactions.py
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)


_FIX_WORDS = {"fix", "fix it", "yes", "go", "proceed", "approve", "approved", "do it", "y"}
_SKIP_WORDS = {"skip", "no", "cancel", "reject", "pass", "n", "nope"}


def parse_approval(text: str) -> str | None:
    """Maps user reply text to "fix" or "skip" decision. Returns None if text is unrecognized."""
    cleaned = text.strip().lower()
    if cleaned in _FIX_WORDS:
        return "fix"
    if cleaned in _SKIP_WORDS:
        return "skip"
    return None


def parse_repo_selection(text: str, available_repos: list[str]) -> str | None:
    """Validates user's repo name reply against available repos list. Returns None if not found."""
    cleaned = text.strip().lower()
    if cleaned in available_repos:
        return cleaned
    return None


def parse_branch_selection(text: str) -> str:
    """Normalizes user's branch name reply by lowercasing and trimming whitespace."""
    return text.strip().lower()


class ThreadWaiter:
    """Waits for a specific reply in a Slack thread. Fully synchronous (threading-based)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._waiters: dict[str, threading.Event] = {}
        self._results: dict[str, dict] = {}

    def wait_for_reply(self, channel: str, thread_ts: str, timeout: float = 600.0) -> dict:
        """Blocks the current thread until a Slack thread reply arrives (like await in JavaScript but with threads)."""
        key = f"{channel}:{thread_ts}"
        event = threading.Event()
        with self._lock:
            self._waiters[key] = event

        logger.info(f"Waiting for reply in {key} (timeout={timeout}s)")
        got_reply = event.wait(timeout=timeout)

        with self._lock:
            self._waiters.pop(key, None)
            result = self._results.pop(key, None)

        if not got_reply or result is None:
            raise TimeoutError(f"No reply received in thread {key} within {timeout}s")

        logger.info(f"Got reply in {key}: {result['text']!r}")
        return result

    def receive_reply(self, channel: str, thread_ts: str, text: str, user: str) -> bool:
        """Called by the Slack event handler when a thread reply comes in. Wakes up the waiting thread."""
        key = f"{channel}:{thread_ts}"
        with self._lock:
            event = self._waiters.get(key)
            if event is None:
                return False
            self._results[key] = {"text": text, "user": user}
            event.set()
        return True

    def cancel(self, channel: str, thread_ts: str) -> None:
        """Cancels a pending wait, unblocking the waiting thread."""
        key = f"{channel}:{thread_ts}"
        with self._lock:
            event = self._waiters.pop(key, None)
            self._results.pop(key, None)
        if event is not None:
            event.set()
