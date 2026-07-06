# tests/test_interactions.py
import pytest


def test_parse_approval_response_fix():
    from slack.interactions import parse_approval

    assert parse_approval("fix") == "fix"
    assert parse_approval("Fix") == "fix"
    assert parse_approval("FIX") == "fix"
    assert parse_approval("  fix  ") == "fix"


def test_parse_approval_response_skip():
    from slack.interactions import parse_approval

    assert parse_approval("skip") == "skip"
    assert parse_approval("Skip") == "skip"
    assert parse_approval("  SKIP  ") == "skip"


def test_parse_approval_response_fix_variants():
    from slack.interactions import parse_approval

    assert parse_approval("yes") == "fix"
    assert parse_approval("Yes") == "fix"
    assert parse_approval("go") == "fix"
    assert parse_approval("proceed") == "fix"
    assert parse_approval("approve") == "fix"
    assert parse_approval("  do it  ") == "fix"
    assert parse_approval("fix it") == "fix"


def test_parse_approval_response_skip_variants():
    from slack.interactions import parse_approval

    assert parse_approval("no") == "skip"
    assert parse_approval("cancel") == "skip"
    assert parse_approval("reject") == "skip"
    assert parse_approval("  pass  ") == "skip"
    assert parse_approval("nope") == "skip"


def test_parse_approval_response_unknown():
    from slack.interactions import parse_approval

    assert parse_approval("maybe") is None
    assert parse_approval("looks good fix it") is None
    assert parse_approval("") is None


def test_parse_repo_selection():
    from slack.interactions import parse_repo_selection

    available = ["billing-service", "core-api", "acme-authentication-backend"]
    assert parse_repo_selection("billing-service", available) == "billing-service"
    assert parse_repo_selection("  core-api  ", available) == "core-api"
    assert parse_repo_selection("unknown-repo", available) is None


def test_parse_branch_selection():
    from slack.interactions import parse_branch_selection

    assert parse_branch_selection("develop") == "develop"
    assert parse_branch_selection("stage") == "stage"
    assert parse_branch_selection("  Develop  ") == "develop"
    assert parse_branch_selection("something-else") == "something-else"


def test_parse_repo_selection_case_insensitive():
    from slack.interactions import parse_repo_selection

    available = ["billing-service", "core-api"]
    # Input is lowercased before matching — case-insensitive
    assert parse_repo_selection("Billing-Service", available) == "billing-service"
    assert parse_repo_selection("CORE-API", available) == "core-api"


def test_parse_branch_selection_lowercases():
    from slack.interactions import parse_branch_selection

    assert parse_branch_selection("DEVELOP") == "develop"
    assert parse_branch_selection("  Stage  ") == "stage"
    assert parse_branch_selection("custom-branch") == "custom-branch"
