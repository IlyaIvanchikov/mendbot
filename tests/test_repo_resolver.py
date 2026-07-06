# tests/test_repo_resolver.py
import pytest


@pytest.fixture
def repos_config():
    return {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
        "Acme-AUTHENTICATION-BACKEND": {"repo": "acme-authentication-backend", "lang": "typescript"},
    }


def test_resolve_from_sentry_project(repos_config):
    from services.repo_resolver import resolve_repo

    result = resolve_repo(
        repos_config=repos_config,
        sentry_project_name="BILLING-SERVICE",
        ticket_summary="",
        ticket_description="",
    )
    assert result == "billing-service"


def test_resolve_from_ticket_text(repos_config):
    """Falls back to scanning ticket text for repo keywords."""
    from services.repo_resolver import resolve_repo

    result = resolve_repo(
        repos_config=repos_config,
        sentry_project_name=None,
        ticket_summary="Fix authentication login flow (Back-End)",
        ticket_description="Users can't login through the authentication service",
    )
    assert result == "acme-authentication-backend"


def test_resolve_returns_none_when_unknown(repos_config):
    from services.repo_resolver import resolve_repo

    result = resolve_repo(
        repos_config=repos_config,
        sentry_project_name=None,
        ticket_summary="Fix something generic (Back-End)",
        ticket_description="Generic description",
    )
    assert result is None


def test_resolve_prefers_more_specific_match():
    """When multiple repos match with same score, prefer the more specific one."""
    from services.repo_resolver import resolve_repo

    config = {
        "Acme-AUTHENTICATION-BACKEND": {"repo": "acme-authentication-backend", "lang": "typescript"},
        "Acme-AUTHORISATION-BACKEND": {"repo": "acme-authorisation-backend", "lang": "typescript"},
    }
    result = resolve_repo(
        repos_config=config,
        sentry_project_name=None,
        ticket_summary="Fix authentication issue",
        ticket_description="Login authentication is broken",
    )
    assert result == "acme-authentication-backend"

    result2 = resolve_repo(
        repos_config=config,
        sentry_project_name=None,
        ticket_summary="Fix authorisation issue",
        ticket_description="Permission authorisation is broken",
    )
    assert result2 == "acme-authorisation-backend"


def test_available_repos_list(repos_config):
    """Returns a formatted list of available repos for Slack fallback."""
    from services.repo_resolver import get_available_repos_list

    result = get_available_repos_list(repos_config)
    assert "billing-service" in result
    assert "core-api" in result


def test_real_config_resolves_by_uppercase_sentry_short_id():
    """The production repos.yaml keys are the UPPERCASE Sentry short-id prefix
    (what parse_sentry_info returns, e.g. "BILLING-SERVICE" from "[BILLING-SERVICE-5DB](…)"),
    so the Priority-1 exact match in resolve_repo fires."""
    from config import load_repos_config
    from services.repo_resolver import resolve_repo

    repos = load_repos_config()  # real config/repos.yaml

    # TypeScript service resolves via exact key match
    assert resolve_repo(repos, "BILLING-SERVICE", "", "") == "billing-service"
    # Python service resolves via exact key match
    assert resolve_repo(repos, "PAYMENT-API", "", "") == "payment-api"
    # Unknown key falls through to no match
    assert resolve_repo(repos, "UNKNOWN-SERVICE", "", "") is None
    # A lowercase slug must NOT resolve via Priority-1 (case-sensitive match)
    assert resolve_repo(repos, "billing-service", "", "") != "node-monorepo"
