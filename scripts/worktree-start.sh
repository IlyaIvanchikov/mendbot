#!/usr/bin/env bash
# scripts/worktree-start.sh
# Creates a git worktree with language-aware dependency installation.
#
# Usage: worktree-start.sh <repo_path> <base_branch> <branch_name>
# Outputs: absolute worktree path on the last line of stdout
# Exit: 0 on success, 1 on failure

set -euo pipefail

REPO_PATH="$1"
BASE_BRANCH="$2"
BRANCH_NAME="$3"

WORKTREE_DIR="$REPO_PATH/worktrees/$BRANCH_NAME"

cd "$REPO_PATH"

# Fetch latest
git fetch --all 2>/dev/null || true

# Clean stale worktree/branch from previous failed runs (ignore errors)
git worktree remove --force "$WORKTREE_DIR" 2>/dev/null || true
git branch -D "$BRANCH_NAME" 2>/dev/null || true
git push origin --delete "$BRANCH_NAME" 2>/dev/null || true
git worktree prune 2>/dev/null || true

# Ensure worktrees/ is in .gitignore
if [ -f .gitignore ]; then
    grep -qxF 'worktrees' .gitignore || echo -e '\nworktrees' >> .gitignore
else
    echo 'worktrees' > .gitignore
fi

# Create the worktree
git worktree add "$WORKTREE_DIR" -b "$BRANCH_NAME" "origin/$BASE_BRANCH"

# Copy .env files if they exist
cp .env* "$WORKTREE_DIR/" 2>/dev/null || true

# Detect language and install dependencies
if [ -f "$WORKTREE_DIR/package.json" ]; then
    echo "Detected JS/TS project, running npm install..." >&2
    (cd "$WORKTREE_DIR" && npm install) >&2 || echo "WARNING: npm install failed" >&2
elif [ -f "$WORKTREE_DIR/pyproject.toml" ]; then
    echo "Detected Python project, running uv sync..." >&2
    (cd "$WORKTREE_DIR" && uv sync) >&2 || echo "WARNING: uv sync failed" >&2
else
    echo "No package.json or pyproject.toml found, skipping dependency install" >&2
fi

# Output the absolute worktree path (last line — caller captures this)
realpath "$WORKTREE_DIR"
