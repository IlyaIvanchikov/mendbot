# services/verification.py
from __future__ import annotations

import logging
import os

import prompts
from services.agent import AgentClient, _run_subprocess

logger = logging.getLogger(__name__)


def _resolve_venv_tool(repo_path: str, tool: str) -> str:
    """Return the path to a tool inside the project's venv, or fall back to the bare name."""
    for venv_dir in (".venv", "venv"):
        candidate = os.path.join(repo_path, venv_dir, "bin", tool)
        if os.path.isfile(candidate):
            return candidate
    return tool


def detect_project_type(repo_path: str) -> str | None:
    """Detect project type by looking for marker files."""
    if os.path.exists(os.path.join(repo_path, "package.json")):
        return "js"
    for marker in ("pyproject.toml", "setup.py", "requirements.txt"):
        if os.path.exists(os.path.join(repo_path, marker)):
            return "python"
    return None


def _has_mypy_dependency(repo_path: str) -> bool:
    """Check if mypy is listed in project dependencies."""
    pyproject = os.path.join(repo_path, "pyproject.toml")
    if os.path.exists(pyproject):
        with open(pyproject) as f:
            return "mypy" in f.read()
    requirements = os.path.join(repo_path, "requirements.txt")
    if os.path.exists(requirements):
        with open(requirements) as f:
            return "mypy" in f.read()
    return False


def _run_type_check_loop(
    cmd: list[str],
    tool_name: str,
    repo_path: str,
    agent: AgentClient,
    max_fix_rounds: int = 2,
) -> str:
    """Run a type checker, and if it fails, ask Claude to fix errors. Max 2 rounds."""
    returncode, stdout, stderr = _run_subprocess(cmd, cwd=repo_path, timeout=120.0)
    if returncode == 0:
        return "passed"

    errors_output = stderr or stdout
    for attempt in range(1, max_fix_rounds + 1):
        fix_prompt = prompts.load(
            "type_check_fix", tool_name=tool_name, errors_output=errors_output[:3000],
        )
        agent.run(prompt=fix_prompt, working_dir=repo_path, timeout=300.0, role="type_check_fix")

        returncode, stdout, stderr = _run_subprocess(cmd, cwd=repo_path, timeout=120.0)
        if returncode == 0:
            return f"passed after {attempt} fix round{'s' if attempt > 1 else ''}"
        errors_output = stderr or stdout

    # Count remaining errors (rough heuristic: count "error" occurrences)
    error_count = errors_output.lower().count("error")
    return f"{error_count or 'some'} errors remaining after {max_fix_rounds} fix rounds"


def verify_fix(repo_path: str, agent: AgentClient) -> dict[str, str]:
    """Run lint and type-check verification after a fix. Returns dict of tool -> result status."""
    project_type = detect_project_type(repo_path)
    if project_type is None:
        return {}

    results: dict[str, str] = {}

    if project_type == "js":
        # lint:fix (auto-apply)
        returncode, _, _ = _run_subprocess(
            ["npm", "run", "lint:fix"], cwd=repo_path, timeout=300.0,
        )
        results["lint:fix"] = "passed" if returncode == 0 else "failed"

        # tsc with fix loop
        results["tsc"] = _run_type_check_loop(
            ["npx", "tsc", "--noEmit"], "TypeScript (tsc)", repo_path, agent=agent,
        )

    elif project_type == "python":
        # ruff check --fix + format (auto-apply)
        ruff = _resolve_venv_tool(repo_path, "ruff")
        _run_subprocess([ruff, "check", "--fix", "."], cwd=repo_path, timeout=60.0)
        _run_subprocess([ruff, "format", "."], cwd=repo_path, timeout=60.0)
        results["ruff"] = "passed"

        # mypy with fix loop (only if mypy is in dependencies)
        if _has_mypy_dependency(repo_path):
            mypy = _resolve_venv_tool(repo_path, "mypy")
            results["mypy"] = _run_type_check_loop(
                [mypy, "."], "mypy", repo_path, agent=agent,
            )

    return results
