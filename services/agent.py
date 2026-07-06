# services/agent.py
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import threading

from pipeline.metrics import ClaudeResult, TokenUsage
from services.stages import STAGES

logger = logging.getLogger(__name__)


def _run_subprocess(
    cmd: list[str], cwd: str, timeout: float,
    stdin_data: str | None = None,
    stream: bool = False,
    env_overrides: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run a subprocess using temp files for output (avoids pipe-inheritance hangs).

    Uses Popen + temp files instead of subprocess.run(capture_output=True) because
    Claude Code spawns child processes (node) that inherit pipes and keep them open
    after the main process exits, causing subprocess.run to hang.

    When stream=True, stdout is printed line-by-line in real time via a polling thread.
    """
    child_env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    if env_overrides:
        child_env.update(env_overrides)

    with tempfile.NamedTemporaryFile(mode="w+", suffix=".out", delete=False) as stdout_f, \
         tempfile.NamedTemporaryFile(mode="w+", suffix=".err", delete=False) as stderr_f:
        stdout_path = stdout_f.name
        stderr_path = stderr_f.name

    try:
        with open(stdout_path, "w") as stdout_w, open(stderr_path, "w") as stderr_w:
            proc = subprocess.Popen(
                cmd, cwd=cwd,
                stdin=subprocess.PIPE if stdin_data else None,
                stdout=stdout_w,
                stderr=stderr_w,
                text=True,
                env=child_env,
            )

        stop_event = None
        stream_thread = None

        if stream:
            stop_event = threading.Event()

            def _stream_lines():
                with open(stdout_path, "r") as reader:
                    while not stop_event.is_set():
                        line = reader.readline()
                        if line:
                            logger.info(f"[Claude] {line.rstrip()}")
                        else:
                            stop_event.wait(0.3)
                    # Drain remaining lines after process exits
                    for line in reader:
                        if line.strip():
                            logger.info(f"[Claude] {line.rstrip()}")

            stream_thread = threading.Thread(target=_stream_lines, daemon=True)
            stream_thread.start()

        try:
            if stdin_data:
                proc.stdin.write(stdin_data)
                proc.stdin.close()
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise TimeoutError(f"Command timed out after {timeout}s")
        finally:
            if stop_event:
                stop_event.set()
            if stream_thread:
                stream_thread.join(timeout=3)

        with open(stdout_path, "r") as f:
            stdout_str = f.read()
        with open(stderr_path, "r") as f:
            stderr_str = f.read()

    finally:
        try:
            os.unlink(stdout_path)
        except OSError:
            pass
        try:
            os.unlink(stderr_path)
        except OSError:
            pass

    log_msg = (
        f"Process exited with code {proc.returncode}, "
        f"stdout={len(stdout_str)} chars, stderr={len(stderr_str)} chars"
    )
    if proc.returncode != 0 and stderr_str:
        log_msg += f" | stderr: {stderr_str[:300]}"
    logger.info(log_msg)
    return proc.returncode, stdout_str, stderr_str


class AgentClient:
    """Client for invoking Claude Code CLI.

    Encapsulates the routing destination — by default, calls hit Anthropic's API.
    Pass base_url to route through a proxy (e.g. claude-code-router) for non-Anthropic models.
    """

    def __init__(self, base_url: str | None = None):
        self._base_url = base_url

    def run(
        self,
        prompt: str,
        working_dir: str,
        model: str | None = None,
        role: str = "diagnosis",
        timeout: float = 600.0,
    ) -> ClaudeResult:
        """Run Claude Code CLI synchronously. Returns ClaudeResult with text, token usage, and model."""
        stage = STAGES.get(role, STAGES["diagnosis"])
        cmd = [
            "claude", "-p",
            "--output-format", "json",
            "--dangerously-skip-permissions",
            *stage.cli_args(),
        ]
        if model:
            cmd.extend(["--model", model])
        cmd.append(prompt)

        env_overrides = (
            {"ANTHROPIC_BASE_URL": self._base_url} if self._base_url else None
        )

        logger.info(f"Running Claude Code in {working_dir} (timeout={timeout}s)")
        returncode, stdout, stderr = _run_subprocess(
            cmd, cwd=working_dir, timeout=timeout, stream=True,
            env_overrides=env_overrides,
        )

        if returncode != 0:
            logger.error(f"Claude Code failed (exit {returncode}): {stderr[:500]}")
            raise RuntimeError(f"Claude Code failed: {stderr[:500]}")

        if not stdout.strip():
            logger.warning(
                f"Claude Code returned empty stdout (len={len(stdout)}). "
                f"stderr len={len(stderr)}, first 200 chars: {stderr[:200]!r}"
            )

        raw = stdout if stdout.strip() else stderr

        # Parse JSON response — Claude CLI returns either a single object or a JSON array
        # (stream format) where the last element with type="result" contains the output.
        text = raw
        result_model = ""
        usage = TokenUsage()

        if raw.strip():
            try:
                data = json.loads(raw)
                result_obj = None
                if isinstance(data, list):
                    for item in reversed(data):
                        if isinstance(item, dict) and item.get("type") == "result":
                            result_obj = item
                            break
                elif isinstance(data, dict):
                    result_obj = data

                if result_obj:
                    text = result_obj.get("result", raw)
                    result_model = result_obj.get("model") or ""
                    u = result_obj.get("usage", result_obj)
                    usage = TokenUsage(
                        input_tokens=u.get("input_tokens", 0),
                        output_tokens=u.get("output_tokens", 0),
                        cache_creation_tokens=u.get("cache_creation_input_tokens", 0),
                        cache_read_tokens=u.get("cache_read_input_tokens", 0),
                    )
                    if not result_model:
                        model_usage = result_obj.get("modelUsage", {})
                        if model_usage:
                            result_model = max(
                                model_usage,
                                key=lambda m: model_usage[m].get("costUSD", 0),
                            )
            except (json.JSONDecodeError, KeyError):
                logger.warning("Could not parse Claude Code JSON response, using raw text")

        return ClaudeResult(text=text, token_usage=usage, model=result_model)


def run_git_sync(
    cmd: list[str], cwd: str, timeout: float = 300.0,
) -> tuple[int, str, str]:
    """Run a git/gh command synchronously. Call from a thread."""
    return _run_subprocess(cmd, cwd=cwd, timeout=timeout)
