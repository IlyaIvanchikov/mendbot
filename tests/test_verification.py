# tests/test_verification.py
import pytest
from unittest.mock import patch, MagicMock


def _mock_claude_result(text="ok"):
    from pipeline.metrics import ClaudeResult, TokenUsage
    return ClaudeResult(text=text, token_usage=TokenUsage(), model="claude-sonnet-4-6")


def test_detect_project_type_js(tmp_path):
    from services.verification import detect_project_type

    (tmp_path / "package.json").write_text('{"name": "test"}')
    assert detect_project_type(str(tmp_path)) == "js"


def test_detect_project_type_python(tmp_path):
    from services.verification import detect_project_type

    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'test'")
    assert detect_project_type(str(tmp_path)) == "python"


def test_detect_project_type_python_requirements(tmp_path):
    from services.verification import detect_project_type

    (tmp_path / "requirements.txt").write_text("flask\n")
    assert detect_project_type(str(tmp_path)) == "python"


def test_detect_project_type_unknown(tmp_path):
    from services.verification import detect_project_type

    assert detect_project_type(str(tmp_path)) is None


def test_resolve_venv_tool_direct_venv(tmp_path):
    """Tool found directly in repo's .venv (non-worktree)."""
    from services.verification import _resolve_venv_tool

    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    mypy_path = venv_bin / "mypy"
    mypy_path.touch()
    mypy_path.chmod(0o755)

    result = _resolve_venv_tool(str(tmp_path), "mypy")
    assert result == str(mypy_path)


def test_resolve_venv_tool_fallback_to_bare(tmp_path):
    """No .venv anywhere — falls back to bare tool name."""
    from services.verification import _resolve_venv_tool

    result = _resolve_venv_tool(str(tmp_path), "ruff")
    assert result == "ruff"


def test_verify_fix_js_all_pass(tmp_path):
    from services.agent import AgentClient
    from services.verification import verify_fix

    (tmp_path / "package.json").write_text('{"name": "test"}')

    agent = AgentClient()
    with patch("services.verification._run_subprocess") as mock_run, \
         patch.object(agent, "run") as mock_claude:
        # lint:fix passes, tsc passes
        mock_run.return_value = (0, "", "")
        results = verify_fix(str(tmp_path), agent=agent)

    assert results["lint:fix"] == "passed"
    assert results["tsc"] == "passed"
    mock_claude.assert_not_called()


def test_verify_fix_js_tsc_fails_then_fixed(tmp_path):
    from services.agent import AgentClient
    from services.verification import verify_fix

    (tmp_path / "package.json").write_text('{"name": "test"}')

    agent = AgentClient()
    with patch("services.verification._run_subprocess") as mock_run, \
         patch.object(agent, "run") as mock_claude:
        mock_claude.return_value = _mock_claude_result()
        # lint:fix passes, tsc fails first, then passes after Claude fix
        mock_run.side_effect = [
            (0, "", ""),                            # lint:fix
            (1, "", "error TS2345: Argument..."),   # tsc attempt 1
            (0, "", ""),                            # tsc attempt 2 (after Claude fix)
        ]
        results = verify_fix(str(tmp_path), agent=agent)

    assert results["lint:fix"] == "passed"
    assert "passed after 1 fix round" in results["tsc"]
    mock_claude.assert_called_once()


def test_verify_fix_js_tsc_fails_after_max_retries(tmp_path):
    from services.agent import AgentClient
    from services.verification import verify_fix

    (tmp_path / "package.json").write_text('{"name": "test"}')

    agent = AgentClient()
    with patch("services.verification._run_subprocess") as mock_run, \
         patch.object(agent, "run") as mock_claude:
        mock_claude.return_value = _mock_claude_result()
        mock_run.side_effect = [
            (0, "", ""),                              # lint:fix
            (1, "", "error TS2345: Argument..."),     # tsc attempt 1
            (1, "", "error TS2345: Argument..."),     # tsc attempt 2
            (1, "", "error TS2345: still broken"),    # tsc attempt 3
        ]
        results = verify_fix(str(tmp_path), agent=agent)

    assert "remaining" in results["tsc"]
    assert mock_claude.call_count == 2  # max 2 fix attempts


def test_verify_fix_python_all_pass(tmp_path):
    from services.agent import AgentClient
    from services.verification import verify_fix

    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'test'\ndependencies = ['mypy']")

    agent = AgentClient()
    with patch("services.verification._run_subprocess") as mock_run, \
         patch.object(agent, "run") as mock_claude:
        mock_claude.return_value = _mock_claude_result()
        mock_run.return_value = (0, "", "")
        results = verify_fix(str(tmp_path), agent=agent)

    assert results["ruff"] == "passed"
    assert results["mypy"] == "passed"


def test_verify_fix_unknown_project_type(tmp_path):
    from services.agent import AgentClient
    from services.verification import verify_fix

    results = verify_fix(str(tmp_path), agent=AgentClient())
    assert results == {}
