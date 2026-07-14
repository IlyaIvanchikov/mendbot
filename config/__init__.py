# config/__init__.py
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


def setup_logging(level: int) -> None:
    """Configure root logging for a frontend channel (each channel picks its level)."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


@dataclass
class AppConfig:
    """Configuration object holding all app settings, like a TypeScript interface.

    Contains credentials and paths for Slack, GitHub, Jira, and Sentry integrations."""
    slack_bot_token: str
    slack_app_token: str
    repos_base_path: str
    github_org: str
    jira_base_url: str
    jira_email: str
    jira_api_token: str
    sentry_base_url: str
    sentry_auth_token: str
    sentry_org: str
    docs_path: str | None = None

    @classmethod
    def from_env(cls) -> AppConfig:
        """Load config from environment variables (like process.env in Node).

        Returns: AppConfig instance with values from env vars or defaults."""
        logger = logging.getLogger(__name__)
        raw_docs_path = os.environ.get("DOCS_PATH")
        if raw_docs_path:
            abs_docs_path = os.path.abspath(raw_docs_path)
            if os.path.isdir(abs_docs_path):
                docs_path = abs_docs_path
            else:
                logger.warning(
                    "DOCS_PATH '%s' does not exist or is not a directory; ignoring.",
                    abs_docs_path,
                )
                docs_path = None
        else:
            docs_path = None
        return cls(
            # Slack tokens are only needed by the slack channel; the slack
            # frontend validates their presence with a clear error.
            slack_bot_token=os.environ.get("SLACK_BOT_TOKEN", ""),
            slack_app_token=os.environ.get("SLACK_APP_TOKEN", ""),
            repos_base_path=os.environ["REPOS_BASE_PATH"],
            github_org=os.environ["GITHUB_ORG"],
            jira_base_url=os.environ["JIRA_BASE_URL"],
            jira_email=os.environ["JIRA_EMAIL"],
            jira_api_token=os.environ["JIRA_API_TOKEN"],
            sentry_base_url=os.environ["SENTRY_BASE_URL"],
            sentry_auth_token=os.environ["SENTRY_AUTH_TOKEN"],
            sentry_org=os.environ.get("SENTRY_ORG", "acme"),
            docs_path=docs_path,
        )


@dataclass
class SecondaryReviewConfig:
    """Configuration for the optional secondary review model."""
    enabled: bool = False
    model: str = ""
    base_url: str = "http://127.0.0.1:3456"

    @classmethod
    def from_env(cls) -> SecondaryReviewConfig:
        return cls(
            enabled=os.environ.get("SECONDARY_REVIEW_ENABLED", "").lower() == "true",
            model=os.environ.get("SECONDARY_REVIEW_MODEL", ""),
            base_url=os.environ.get("SECONDARY_REVIEW_BASE_URL", "http://127.0.0.1:3456"),
        )


CONFIG_DIR = Path(__file__).parent


def load_repos_config(path: str | None = None) -> dict:
    """Load YAML file mapping Sentry project names to repository information.

    Args: path (optional): Custom path to repos.yaml; defaults to config/repos.yaml.
    Returns: Dict with key "sentry_project_map" containing the mapping."""
    path = path or str(CONFIG_DIR / "repos.yaml")
    with open(path) as f:
        data = yaml.safe_load(f)
    return data["sentry_project_map"]


def load_branches_config(path: str | None = None) -> dict:
    """Load YAML file with branch routing rules for different versions and repos.

    Args: path (optional): Custom path to branches.yaml; defaults to config/branches.yaml.
    Returns: Dict containing default branch mappings and repo-specific overrides."""
    path = path or str(CONFIG_DIR / "branches.yaml")
    with open(path) as f:
        return yaml.safe_load(f)


def resolve_base_branch(branches: dict, repo_name: str, version: str) -> str | None:
    """Pick the target git branch based on version and repo, checking overrides first.

    Args: branches: Branch config dict. repo_name: Repository name. version: Semantic version string.
    Returns: Branch name (str) or None if no match found."""
    overrides = branches.get("overrides") or {}
    if repo_name in overrides and version in overrides[repo_name]:
        return overrides[repo_name][version]
    return branches["default"].get(version)


def resolve_pr_target(branches: dict) -> str:
    """Return the branch every PR should merge into (the `--base` of the PR).

    This is decoupled from the branch BASE (where the fix branch is cut from):
    an 8.2 fix is cut from `stage` but its PR still targets `develop`. Driven by
    the global `pr_target` key in branches.yaml; defaults to "develop".

    Args: branches: Branch config dict.
    Returns: PR target branch name (str)."""
    return branches.get("pr_target") or "develop"


def extract_fix_version_number(version_name: str) -> str | None:
    """Extract semantic version number from a string like "v8.1.1" or "release-8.1".

    Args: version_name: Version string that may contain prefix or suffix text.
    Returns: Version number (e.g., "8.1.1") or None if not found."""
    match = re.search(r"(\d+\.\d+(?:\.\d+)?)", version_name)
    return match.group(1) if match else None


def load_pricing(path: str | None = None) -> dict:
    """Load model pricing table from JSON file. Returns empty dict if file missing."""
    path = path or str(CONFIG_DIR / "pricing.json")
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        logging.getLogger(__name__).warning(f"Pricing file not found: {path}. Cost estimation disabled.")
        return {}
