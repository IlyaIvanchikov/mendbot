# tests/test_agent.py
import json
import pytest
from unittest.mock import patch, MagicMock


def test_agent_client_run_returns_claude_result():
    from services.agent import AgentClient
    from pipeline.metrics import ClaudeResult

    json_response = json.dumps({
        "type": "result",
        "subtype": "success",
        "result": "diagnosis output text",
        "model": "claude-sonnet-4-6",
        "input_tokens": 1500,
        "output_tokens": 800,
        "cache_creation_input_tokens": 100,
        "cache_read_input_tokens": 500,
    })

    with patch("services.agent._run_subprocess") as mock_run:
        mock_run.return_value = (0, json_response, "")
        result = AgentClient().run(
            prompt="test prompt",
            working_dir="/tmp/repo",
            timeout=60.0,
        )
        assert isinstance(result, ClaudeResult)
        assert result.text == "diagnosis output text"
        assert result.model == "claude-sonnet-4-6"
        assert result.token_usage.input_tokens == 1500
        assert result.token_usage.output_tokens == 800
        assert result.token_usage.cache_creation_tokens == 100
        assert result.token_usage.cache_read_tokens == 500


def test_agent_client_handles_stream_json_array():
    """Claude CLI --output-format json returns a JSON array (stream format)."""
    from services.agent import AgentClient
    from pipeline.metrics import ClaudeResult

    stream_response = json.dumps([
        {"type": "system", "subtype": "init", "cwd": "/tmp/repo"},
        {"type": "assistant", "message": "Analyzing..."},
        {
            "type": "result",
            "subtype": "success",
            "result": "The root cause is a missing null check.",
            "usage": {
                "input_tokens": 15,
                "output_tokens": 6897,
                "cache_creation_input_tokens": 41344,
                "cache_read_input_tokens": 304295,
            },
            "modelUsage": {
                "claude-opus-4-7": {
                    "inputTokens": 15,
                    "outputTokens": 6897,
                    "costUSD": 0.58,
                },
                "claude-haiku-4-5-20251001": {
                    "inputTokens": 48,
                    "outputTokens": 3072,
                    "costUSD": 0.17,
                },
            },
        },
    ])

    with patch("services.agent._run_subprocess") as mock_run:
        mock_run.return_value = (0, stream_response, "")
        result = AgentClient().run(
            prompt="test prompt",
            working_dir="/tmp/repo",
            timeout=60.0,
        )
        assert isinstance(result, ClaudeResult)
        assert result.text == "The root cause is a missing null check."
        # Model extracted from modelUsage (highest cost)
        assert result.model == "claude-opus-4-7"
        assert result.token_usage.input_tokens == 15
        assert result.token_usage.output_tokens == 6897
        assert result.token_usage.cache_creation_tokens == 41344
        assert result.token_usage.cache_read_tokens == 304295


def test_agent_client_raises_on_failure():
    from services.agent import AgentClient

    with patch("services.agent._run_subprocess") as mock_run:
        mock_run.return_value = (1, "", "some error")
        with pytest.raises(RuntimeError, match="Claude Code failed"):
            AgentClient().run(prompt="test", working_dir="/tmp/repo")


def test_agent_client_default_no_env_overrides():
    """AgentClient() passes no env_overrides to subprocess."""
    from unittest.mock import patch
    from services.agent import AgentClient

    with patch("services.agent._run_subprocess") as mock_sub:
        mock_sub.return_value = (0, '{"result": "hi", "model": "x"}', "")
        client = AgentClient()
        client.run(prompt="p", working_dir="/tmp", model="m")

    _, kwargs = mock_sub.call_args
    assert kwargs.get("env_overrides") is None


def test_agent_client_proxy_injects_base_url():
    """AgentClient(base_url=...) injects ANTHROPIC_BASE_URL into subprocess env."""
    from unittest.mock import patch
    from services.agent import AgentClient

    with patch("services.agent._run_subprocess") as mock_sub:
        mock_sub.return_value = (0, '{"result": "hi", "model": "x"}', "")
        client = AgentClient(base_url="http://127.0.0.1:3456")
        client.run(prompt="p", working_dir="/tmp", model="m")

    _, kwargs = mock_sub.call_args
    assert kwargs["env_overrides"] == {"ANTHROPIC_BASE_URL": "http://127.0.0.1:3456"}


def test_agent_client_review_role_disables_mcp():
    """Review role passes --strict-mcp-config + empty config to keep tools under OpenAI's 128-tool cap."""
    from unittest.mock import patch
    from services.agent import AgentClient

    with patch("services.agent._run_subprocess") as mock_sub:
        mock_sub.return_value = (0, '{"result": "ok", "model": "x"}', "")
        AgentClient().run(prompt="p", working_dir="/tmp", role="review", model="m")

    cmd = mock_sub.call_args[0][0]
    assert "--strict-mcp-config" in cmd
    mcp_idx = cmd.index("--mcp-config")
    assert cmd[mcp_idx + 1].endswith("empty_mcp_config.json")


def test_agent_client_non_review_role_does_not_disable_mcp():
    """Diagnosis/fix roles keep MCP servers loaded (they may use them)."""
    from unittest.mock import patch
    from services.agent import AgentClient

    with patch("services.agent._run_subprocess") as mock_sub:
        mock_sub.return_value = (0, '{"result": "ok", "model": "x"}', "")
        AgentClient().run(prompt="p", working_dir="/tmp", role="diagnosis", model="m")

    cmd = mock_sub.call_args[0][0]
    assert "--strict-mcp-config" not in cmd
    assert "--mcp-config" not in cmd


def test_run_subprocess_merges_env_overrides(monkeypatch, tmp_path):
    """_run_subprocess merges env_overrides into the subprocess env."""
    from services.agent import _run_subprocess

    # Use `env` command to print env vars; works on Linux/macOS
    monkeypatch.setenv("BASE_VAR", "from_parent")
    returncode, stdout, _ = _run_subprocess(
        ["env"], cwd=str(tmp_path), timeout=10.0,
        env_overrides={"INJECTED": "yes", "BASE_VAR": "overridden"},
    )
    assert returncode == 0
    assert "INJECTED=yes" in stdout
    assert "BASE_VAR=overridden" in stdout
