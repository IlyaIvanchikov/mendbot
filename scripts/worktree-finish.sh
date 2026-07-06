#!/usr/bin/env bash
# scripts/worktree-finish.sh
# Removes a git worktree and cleans up its branch.
#
# Usage: worktree-finish.sh <repo_path> <worktree_path> <branch_name>
# Exit: 0 always (best-effort cleanup)

set -uo pipefail

REPO_PATH="$1"
WORKTREE_PATH="$2"
BRANCH_NAME="$3"

cd "$REPO_PATH"

# Remove worktree (retry with --force if needed)
git worktree remove "$WORKTREE_PATH" 2>/dev/null || \
    git worktree remove --force "$WORKTREE_PATH" 2>/dev/null || true

# Delete local branch
git branch -D "$BRANCH_NAME" 2>/dev/null || true

# Prune stale worktree metadata
git worktree prune 2>/dev/null || true
