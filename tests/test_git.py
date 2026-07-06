# tests/test_git.py
import pytest
from unittest.mock import patch


def test_push_branch():
    from services.git import push_branch

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "", "")
        push_branch("/tmp/repo", "PROJ-123-fix-bug")
        calls = [str(c) for c in mock_run.call_args_list]
        assert any("push" in c for c in calls)
        assert any("PROJ-123-fix-bug" in c for c in calls)


def test_create_pr():
    from services.git import create_pr

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "https://github.com/org/repo/pull/456", "")
        url = create_pr(
            repo_path="/tmp/repo",
            branch_name="PROJ-123-fix-bug",
            base_branch="develop",
            title="PROJ-123: Fix null pipeline state",
            body="Fixes the null pointer exception.",
        )
        assert url == "https://github.com/org/repo/pull/456"
        calls = [str(c) for c in mock_run.call_args_list]
        assert any("gh" in c and "pr" in c for c in calls)


def test_push_branch_raises_on_failure():
    from services.git import push_branch

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (1, "", "fatal: Authentication failed")
        with pytest.raises(RuntimeError, match="git push failed"):
            push_branch("/tmp/repo", "PROJ-123-fix-bug")


def test_create_worktree():
    from services.git import create_worktree

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "/tmp/repo/worktrees/PROJ-123-fix-bug\n", "")
        path = create_worktree("/tmp/repo", "develop", "PROJ-123-fix-bug")
        assert path == "/tmp/repo/worktrees/PROJ-123-fix-bug"
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "bash"
        assert "worktree-start.sh" in cmd[1]
        assert cmd[2] == "/tmp/repo"
        assert cmd[3] == "develop"
        assert cmd[4] == "PROJ-123-fix-bug"


def test_remove_worktree():
    from services.git import remove_worktree

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "", "")
        remove_worktree("/tmp/repo", "/tmp/repo/worktrees/PROJ-123-fix-bug", "PROJ-123-fix-bug")
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "bash"
        assert "worktree-finish.sh" in cmd[1]
        assert cmd[2] == "/tmp/repo"
        assert cmd[3] == "/tmp/repo/worktrees/PROJ-123-fix-bug"
        assert cmd[4] == "PROJ-123-fix-bug"


def test_create_worktree_raises_on_script_failure():
    """create_worktree raises RuntimeError when the script fails."""
    from services.git import create_worktree

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (1, "", "fatal: origin/develop not found")
        with pytest.raises(RuntimeError, match="worktree-start.sh failed"):
            create_worktree("/tmp/repo", "develop", "PROJ-123-fix-bug")


def test_create_pr_raises_on_failure():
    from services.git import create_pr

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (1, "", "permission denied")
        with pytest.raises(RuntimeError, match="PR creation failed"):
            create_pr(
                repo_path="/tmp/repo",
                branch_name="PROJ-123-fix",
                base_branch="develop",
                title="test",
                body="test",
            )


def test_update_pr_body():
    from services.git import update_pr_body

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "", "")
        update_pr_body("/tmp/repo", "https://github.com/org/repo/pull/42", "\n## Related PRs\n- other-repo: url")
        calls = [c.args[0] for c in mock_run.call_args_list]
        assert any("gh" in str(c) and "pr" in str(c) and "edit" in str(c) for c in calls)


def test_delete_remote_branch():
    from services.git import delete_remote_branch

    with patch("services.git.run_git_sync") as mock_run:
        mock_run.return_value = (0, "", "")
        delete_remote_branch("/tmp/repo", "PROJ-123-fix--billing-service")
        calls = [c.args[0] for c in mock_run.call_args_list]
        assert any("push" in str(c) and "--delete" in str(c) for c in calls)


def test_node_install_command_detects_package_manager(tmp_path):
    """Picks the Node package manager by lockfile — the Acme monorepos are pnpm
    (catalog: protocol), which npm cannot install."""
    from services.git import _node_install_command

    (tmp_path / "package.json").write_text("{}")
    assert _node_install_command(str(tmp_path))[0] == "npm"  # no lockfile → npm

    (tmp_path / "yarn.lock").write_text("")
    assert _node_install_command(str(tmp_path))[0] == "yarn"

    (tmp_path / "pnpm-lock.yaml").write_text("")  # pnpm takes precedence
    assert _node_install_command(str(tmp_path))[0] == "pnpm"

    assert "--ignore-scripts" in _node_install_command(str(tmp_path))


