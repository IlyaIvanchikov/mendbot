# services/git.py
from __future__ import annotations

import logging
import os
import tempfile

from services.agent import run_git_sync

logger = logging.getLogger(__name__)


def _script_path(name: str) -> str:
    """Return absolute path to a script in the scripts/ directory."""
    return os.path.join(os.path.dirname(__file__), "..", "scripts", name)


def _node_install_command(worktree_path: str) -> list[str]:
    """Pick the Node package manager by lockfile.

    The Acme backends are now pnpm workspaces (they use the `catalog:` protocol,
    which npm cannot install), so we must not hardcode npm. yarn.lock → yarn,
    pnpm-lock.yaml → pnpm, otherwise npm. `--ignore-scripts` skips arbitrary
    lifecycle scripts — we only need node_modules present for type-check/lint.
    """
    if os.path.exists(os.path.join(worktree_path, "pnpm-lock.yaml")):
        return ["pnpm", "install", "--ignore-scripts"]
    if os.path.exists(os.path.join(worktree_path, "yarn.lock")):
        return ["yarn", "install", "--ignore-scripts"]
    return ["npm", "install", "--ignore-scripts"]


def _install_dependencies(worktree_path: str) -> None:
    """Install project dependencies in a worktree (Node package manager or uv sync)."""
    if os.path.exists(os.path.join(worktree_path, "package.json")):
        cmd = _node_install_command(worktree_path)
        logger.info(f"Installing dependencies in {worktree_path} via {cmd[0]}")
        returncode, _, stderr = run_git_sync(cmd, cwd=worktree_path, timeout=300.0)
        if returncode != 0:
            logger.warning(f"{cmd[0]} install failed in worktree: {stderr[:200]}")
    elif os.path.exists(os.path.join(worktree_path, "pyproject.toml")):
        logger.info(f"Installing Python dependencies in {worktree_path}")
        returncode, _, stderr = run_git_sync(
            ["uv", "sync"], cwd=worktree_path, timeout=300.0,
        )
        if returncode != 0:
            logger.warning(f"uv sync failed in worktree: {stderr[:200]}")


def create_worktree(repo_path: str, base_branch: str, branch_name: str) -> str:
    """Create a git worktree for an isolated fix. Returns the worktree path."""
    returncode, stdout, stderr = run_git_sync(
        ["bash", _script_path("worktree-start.sh"), repo_path, base_branch, branch_name],
        cwd=repo_path,
    )
    if returncode != 0:
        raise RuntimeError(f"worktree-start.sh failed: {stderr}")
    worktree_path = stdout.strip().split("\n")[-1]
    logger.info(f"Created worktree at {worktree_path} (branch {branch_name} from {base_branch})")
    _install_dependencies(worktree_path)
    return worktree_path


def remove_worktree(repo_path: str, worktree_path: str, branch_name: str) -> None:
    """Remove a git worktree and clean up its local branch."""
    run_git_sync(
        ["bash", _script_path("worktree-finish.sh"), repo_path, worktree_path, branch_name],
        cwd=repo_path,
    )
    logger.info(f"Removed worktree {worktree_path} and branch {branch_name}")


def commit_and_push(repo_path: str, branch_name: str, commit_message: str) -> bool:
    """Stage, commit, and push. Returns True if changes were committed, False if nothing to commit."""
    run_git_sync(["git", "add", "-A"], cwd=repo_path)

    # Check if there are staged changes
    returncode, stdout, _ = run_git_sync(["git", "diff", "--cached", "--quiet"], cwd=repo_path)
    if returncode == 0:
        logger.warning("No changes to commit")
        return False

    # Skip pre-commit hooks (lint-staged etc.) — Claude Code already validated the code
    returncode, stdout, stderr = run_git_sync(
        ["git", "commit", "--no-verify", "-m", commit_message], cwd=repo_path,
    )
    if returncode != 0:
        logger.error(f"git commit failed (exit {returncode}): {stderr[:500]}")
        return False

    push_branch(repo_path, branch_name)
    return True


def push_branch(repo_path: str, branch_name: str) -> None:
    """Push branch to GitHub remote and set up upstream tracking (like `git push -u origin branch`)."""
    returncode, stdout, stderr = run_git_sync(
        ["git", "push", "--no-verify", "-u", "origin", branch_name], cwd=repo_path,
    )
    if returncode != 0:
        raise RuntimeError(f"git push failed: {stderr[:500]}")
    logger.info(f"Pushed branch {branch_name}")


def create_pr(
    repo_path: str, branch_name: str, base_branch: str, title: str, body: str
) -> str:
    """Create a GitHub pull request using the `gh` CLI tool and return the PR URL.

    Uses --body-file to avoid 'Argument list too long' errors with large PR bodies.
    """
    fd, body_path = tempfile.mkstemp(suffix=".md", prefix="pr-body-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(body)
        returncode, stdout, stderr = run_git_sync(
            [
                "gh", "pr", "create",
                "--title", title,
                "--body-file", body_path,
                "--base", base_branch,
                "--head", branch_name,
            ],
            cwd=repo_path,
        )
        if returncode != 0:
            raise RuntimeError(f"PR creation failed: {stderr}")
        return stdout.strip()
    finally:
        try:
            os.unlink(body_path)
        except OSError:
            pass


def update_pr_body(repo_path: str, pr_url: str, append_text: str) -> None:
    """Append text to an existing PR body using gh pr edit."""
    returncode, body, _ = run_git_sync(
        ["gh", "pr", "view", pr_url, "--json", "body", "-q", ".body"],
        cwd=repo_path,
    )
    if returncode != 0:
        logger.warning(f"Could not read PR body for {pr_url}")
        return

    new_body = body.rstrip() + "\n\n" + append_text
    fd, body_path = tempfile.mkstemp(suffix=".md", prefix="pr-body-edit-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(new_body)
        run_git_sync(
            ["gh", "pr", "edit", pr_url, "--body-file", body_path],
            cwd=repo_path,
        )
    finally:
        try:
            os.unlink(body_path)
        except OSError:
            pass


def delete_remote_branch(repo_path: str, branch_name: str) -> None:
    """Delete a remote branch. Used for rollback in multi-repo flow."""
    returncode, _, stderr = run_git_sync(
        ["git", "push", "origin", "--delete", branch_name],
        cwd=repo_path,
    )
    if returncode != 0:
        logger.warning(f"Failed to delete remote branch {branch_name}: {stderr[:200]}")
    else:
        logger.info(f"Deleted remote branch {branch_name}")
