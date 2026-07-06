# tests/test_config.py
import os
import pytest
from unittest.mock import patch


def test_load_repos_config(tmp_path):
    """repos.yaml is parsed into a dict keyed by Sentry project name."""
    yaml_content = """
sentry_project_map:
  BILLING-SERVICE:
    repo: billing-service
    lang: typescript
  CORE-API:
    repo: core-api
    lang: python
"""
    yaml_file = tmp_path / "repos.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_repos_config

    result = load_repos_config(str(yaml_file))
    assert result["BILLING-SERVICE"]["repo"] == "billing-service"
    assert result["BILLING-SERVICE"]["lang"] == "typescript"
    assert result["CORE-API"]["lang"] == "python"


def test_load_branches_config(tmp_path):
    """branches.yaml is parsed into default + overrides."""
    yaml_content = """
default:
  "8.2": develop
  "8.1.1": stage

overrides:
  payment-api:
    "8.1.1": v7.3.x
"""
    yaml_file = tmp_path / "branches.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_branches_config

    result = load_branches_config(str(yaml_file))
    assert result["default"]["8.2"] == "develop"
    assert result["default"]["8.1.1"] == "stage"
    assert result["overrides"]["payment-api"]["8.1.1"] == "v7.3.x"


def test_resolve_base_branch_default(tmp_path):
    """Default branch mapping works for normal repos."""
    yaml_content = """
default:
  "8.2": develop
  "8.1.1": stage
overrides:
  payment-api:
    "8.1.1": v7.3.x
"""
    yaml_file = tmp_path / "branches.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_branches_config, resolve_base_branch

    branches = load_branches_config(str(yaml_file))
    assert resolve_base_branch(branches, "billing-service", "8.2") == "develop"
    assert resolve_base_branch(branches, "billing-service", "8.1.1") == "stage"


def test_resolve_base_branch_override(tmp_path):
    """Override branch mapping works for payment-api."""
    yaml_content = """
default:
  "8.2": develop
  "8.1.1": stage
overrides:
  payment-api:
    "8.1.1": v7.3.x
"""
    yaml_file = tmp_path / "branches.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_branches_config, resolve_base_branch

    branches = load_branches_config(str(yaml_file))
    assert resolve_base_branch(branches, "payment-api", "8.1.1") == "v7.3.x"
    assert resolve_base_branch(branches, "payment-api", "8.2") == "develop"


def test_resolve_base_branch_unknown_version(tmp_path):
    """Unknown fix version returns None."""
    yaml_content = """
default:
  "8.2": develop
overrides: {}
"""
    yaml_file = tmp_path / "branches.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_branches_config, resolve_base_branch

    branches = load_branches_config(str(yaml_file))
    assert resolve_base_branch(branches, "billing-service", "9.0") is None


def test_resolve_pr_target_from_config(tmp_path):
    """PR target comes from the global pr_target key, decoupled from the base."""
    yaml_content = """
pr_target: develop
default:
  "8.2": stage
  "8.3": develop
"""
    yaml_file = tmp_path / "branches.yaml"
    yaml_file.write_text(yaml_content)

    from config import load_branches_config, resolve_base_branch, resolve_pr_target

    branches = load_branches_config(str(yaml_file))
    # 8.2 is cut from stage but the PR still targets develop.
    assert resolve_base_branch(branches, "billing-service", "8.2") == "stage"
    assert resolve_pr_target(branches) == "develop"


def test_resolve_pr_target_defaults_to_develop():
    """Missing pr_target key falls back to develop."""
    from config import resolve_pr_target

    assert resolve_pr_target({}) == "develop"


def test_extract_fix_version_number():
    """Extract version number from Jira fix version name."""
    from config import extract_fix_version_number

    assert extract_fix_version_number("v8.1.1") == "8.1.1"
    assert extract_fix_version_number("v8.2") == "8.2"
    assert extract_fix_version_number("8.1.1") == "8.1.1"
    assert extract_fix_version_number("Version 8.2") == "8.2"


def test_app_config_from_env():
    """AppConfig loads from environment variables."""
    env = {
        "SLACK_BOT_TOKEN": "xoxb-test",
        "SLACK_APP_TOKEN": "xapp-test",
        "REPOS_BASE_PATH": "/tmp/repos",
        "GITHUB_ORG": "TestOrg",
        "JIRA_BASE_URL": "https://test.atlassian.net",
        "JIRA_EMAIL": "test@example.com",
        "JIRA_API_TOKEN": "test-token",
        "SENTRY_BASE_URL": "https://sentry.test.com",
        "SENTRY_AUTH_TOKEN": "test-token",
        "SENTRY_ORG": "test-org",
    }
    with patch.dict(os.environ, env, clear=False):
        from config import AppConfig

        cfg = AppConfig.from_env()
        assert cfg.slack_bot_token == "xoxb-test"
        assert cfg.repos_base_path == "/tmp/repos"
        assert cfg.sentry_base_url == "https://sentry.test.com"
        assert cfg.sentry_auth_token == "test-token"
        assert cfg.sentry_org == "test-org"


def test_load_pricing_from_file(tmp_path):
    import json
    from config import load_pricing

    pricing_file = tmp_path / "pricing.json"
    pricing_file.write_text(json.dumps({
        "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_write": 3.75, "cache_read": 0.3}
    }))
    result = load_pricing(str(pricing_file))
    assert result["claude-sonnet-4-6"]["input"] == 3.0


def test_load_pricing_missing_file_returns_empty():
    from config import load_pricing

    result = load_pricing("/nonexistent/pricing.json")
    assert result == {}


def test_app_config_docs_path_from_env(tmp_path):
    """AppConfig loads DOCS_PATH when set."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    env = {
        "SLACK_BOT_TOKEN": "xoxb-test",
        "SLACK_APP_TOKEN": "xapp-test",
        "REPOS_BASE_PATH": "/tmp/repos",
        "GITHUB_ORG": "TestOrg",
        "JIRA_BASE_URL": "https://test.atlassian.net",
        "JIRA_EMAIL": "test@example.com",
        "JIRA_API_TOKEN": "test-token",
        "SENTRY_BASE_URL": "https://sentry.test.com",
        "SENTRY_AUTH_TOKEN": "test-token",
        "SENTRY_ORG": "test-org",
        "DOCS_PATH": str(docs_dir),
    }
    with patch.dict(os.environ, env, clear=False):
        from config import AppConfig
        cfg = AppConfig.from_env()
        assert cfg.docs_path == str(docs_dir)


def test_app_config_docs_path_defaults_to_none():
    """AppConfig defaults docs_path to None when DOCS_PATH not set."""
    env = {
        "SLACK_BOT_TOKEN": "xoxb-test",
        "SLACK_APP_TOKEN": "xapp-test",
        "REPOS_BASE_PATH": "/tmp/repos",
        "GITHUB_ORG": "TestOrg",
        "JIRA_BASE_URL": "https://test.atlassian.net",
        "JIRA_EMAIL": "test@example.com",
        "JIRA_API_TOKEN": "test-token",
        "SENTRY_BASE_URL": "https://sentry.test.com",
        "SENTRY_AUTH_TOKEN": "test-token",
        "SENTRY_ORG": "test-org",
    }
    with patch.dict(os.environ, env, clear=True):
        from config import AppConfig
        cfg = AppConfig.from_env()
        assert cfg.docs_path is None


def test_secondary_review_config_defaults():
    """SecondaryReviewConfig defaults to disabled with empty model."""
    from config import SecondaryReviewConfig

    cfg = SecondaryReviewConfig()
    assert cfg.enabled is False
    assert cfg.model == ""


def test_secondary_review_config_from_env(monkeypatch):
    """SecondaryReviewConfig.from_env reads env vars."""
    from config import SecondaryReviewConfig

    monkeypatch.setenv("SECONDARY_REVIEW_ENABLED", "true")
    monkeypatch.setenv("SECONDARY_REVIEW_MODEL", "gpt-5")
    cfg = SecondaryReviewConfig.from_env()
    assert cfg.enabled is True
    assert cfg.model == "gpt-5"


def test_secondary_review_config_from_env_disabled(monkeypatch):
    """SecondaryReviewConfig.from_env defaults to disabled when env vars missing."""
    from config import SecondaryReviewConfig

    monkeypatch.delenv("SECONDARY_REVIEW_ENABLED", raising=False)
    monkeypatch.delenv("SECONDARY_REVIEW_MODEL", raising=False)
    cfg = SecondaryReviewConfig.from_env()
    assert cfg.enabled is False
    assert cfg.model == ""


def test_app_config_docs_path_nonexistent_warns_and_skips():
    """AppConfig warns and sets docs_path=None if path doesn't exist."""
    env = {
        "SLACK_BOT_TOKEN": "xoxb-test",
        "SLACK_APP_TOKEN": "xapp-test",
        "REPOS_BASE_PATH": "/tmp/repos",
        "GITHUB_ORG": "TestOrg",
        "JIRA_BASE_URL": "https://test.atlassian.net",
        "JIRA_EMAIL": "test@example.com",
        "JIRA_API_TOKEN": "test-token",
        "SENTRY_BASE_URL": "https://sentry.test.com",
        "SENTRY_AUTH_TOKEN": "test-token",
        "SENTRY_ORG": "test-org",
        "DOCS_PATH": "/nonexistent/path/to/docs",
    }
    with patch.dict(os.environ, env, clear=True):
        from config import AppConfig
        cfg = AppConfig.from_env()
        assert cfg.docs_path is None


def test_secondary_review_config_base_url_default():
    """SecondaryReviewConfig defaults base_url to ccr's default address."""
    from config import SecondaryReviewConfig

    cfg = SecondaryReviewConfig()
    assert cfg.base_url == "http://127.0.0.1:3456"


def test_secondary_review_config_base_url_from_env(monkeypatch):
    """SecondaryReviewConfig.from_env reads SECONDARY_REVIEW_BASE_URL."""
    from config import SecondaryReviewConfig

    monkeypatch.setenv("SECONDARY_REVIEW_BASE_URL", "http://example.com:9000")
    cfg = SecondaryReviewConfig.from_env()
    assert cfg.base_url == "http://example.com:9000"
