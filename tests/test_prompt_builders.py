# tests/test_prompt_builders.py
import json
import pytest
from unittest.mock import patch, MagicMock


def test_build_diagnosis_prompt():
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="TypeError: Cannot read properties of undefined",
        sentry_context="Stack trace here...",
        jira_description="Users report crash when saving pipeline",
        repo_name="billing-service",
    )
    assert "TypeError" in prompt
    assert "Stack trace here" in prompt
    assert "pipeline" in prompt.lower()
    assert "Do not modify any files" in prompt


def test_build_diagnosis_prompt_includes_pre_analysis():
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="TypeError in UserService",
        sentry_context="Stack trace...",
        jira_description="Users crash on login",
        repo_name="billing-service",
    )
    # Pre-analysis instructions
    assert "callers" in prompt.lower() or "caller" in prompt.lower()
    assert "test" in prompt.lower()
    assert "similar pattern" in prompt.lower() or "Similar Patterns" in prompt
    # New response section
    assert "Similar Patterns" in prompt


def test_build_fix_prompt():
    from services.prompt_builders import build_fix_prompt

    diagnosis = (
        "## Root Cause\nMissing LEFT JOIN in PipelineRepository\n\n"
        "## Data Flow\nSome long data flow...\n\n"
        "## Affected Files\n- src/repo.ts line 42\n\n"
        "## Proposed Fix\nAdd LEFT JOIN to the query\n\n"
        "## Risk\nLow"
    )
    prompt = build_fix_prompt(diagnosis_report=diagnosis, repo_name="billing-service")
    assert "LEFT JOIN" in prompt
    assert "<root_cause>" in prompt
    assert "verify your fix addresses the exact error" in prompt.lower()
    assert "src/repo.ts" in prompt
    # Data Flow should NOT be included (keeps the prompt small)
    assert "Some long data flow" not in prompt


def test_build_fix_prompt_includes_pre_research():
    from services.prompt_builders import build_fix_prompt

    diagnosis = (
        "## Root Cause\nMissing null check\n\n"
        "## Affected Files\n- src/service.ts\n\n"
        "## Similar Patterns at Risk\n- src/other.ts line 55 has the same issue\n\n"
        "## Proposed Fix\nAdd null check before access\n\n"
        "## Risk\nLow"
    )
    prompt = build_fix_prompt(diagnosis_report=diagnosis, repo_name="billing-service")
    # Pre-research instructions
    assert "coding style" in prompt.lower() or "code style" in prompt.lower()
    assert "similar patterns" in prompt.lower() or "Similar Patterns" in prompt
    # Similar patterns section is passed through
    assert "src/other.ts" in prompt


def test_build_fix_prompt_fallback():
    from services.prompt_builders import build_fix_prompt

    prompt = build_fix_prompt(
        diagnosis_report="Plain text without sections",
        repo_name="billing-service",
    )
    assert "Plain text without sections" in prompt


def test_parse_diagnosis_output_json():
    from services.prompt_builders import parse_diagnosis_output

    claude_output = json.dumps({
        "result": "## Root Cause\nMissing LEFT JOIN\n\n## Risk\nLow",
        "cost_usd": 0.05,
    })
    result = parse_diagnosis_output(claude_output)
    assert "Root Cause" in result or "LEFT JOIN" in result


def test_parse_diagnosis_output_plain_text():
    from services.prompt_builders import parse_diagnosis_output

    result = parse_diagnosis_output("Plain text diagnosis output")
    assert result == "Plain text diagnosis output"


def test_extract_json_plain():
    from services.prompt_builders import extract_json_from_text

    data = extract_json_from_text('{"summary": "test", "count": 1}')
    assert data["summary"] == "test"
    assert data["count"] == 1


def test_extract_json_markdown_code_block():
    from services.prompt_builders import extract_json_from_text

    raw = '```json\n{"summary": "hello"}\n```'
    data = extract_json_from_text(raw)
    assert data["summary"] == "hello"


def test_extract_json_with_preamble():
    from services.prompt_builders import extract_json_from_text

    raw = 'Here is the JSON result:\n{"key": "PROJ-123", "status": "open"}'
    data = extract_json_from_text(raw)
    assert data["key"] == "PROJ-123"


def test_extract_json_with_trailing_text():
    from services.prompt_builders import extract_json_from_text

    raw = '{"a": 1}\n\nLet me know if you need anything else.'
    data = extract_json_from_text(raw)
    assert data["a"] == 1


def test_extract_json_nested_braces():
    from services.prompt_builders import extract_json_from_text

    raw = 'Result: {"project": {"slug": "my-proj"}, "count": 5}'
    data = extract_json_from_text(raw)
    assert data["project"]["slug"] == "my-proj"


def test_extract_json_raises_on_no_json():
    from services.prompt_builders import extract_json_from_text

    with pytest.raises(ValueError, match="Could not extract JSON"):
        extract_json_from_text("No JSON here at all")


def test_build_diagnosis_prompt_with_docs_path():
    """Diagnosis prompt includes docs phase when docs_path is provided."""
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="TypeError: Cannot read properties",
        sentry_context="Stack trace here...",
        jira_description="Users report crash",
        repo_name="billing-service",
        docs_path="/tmp/ba-docs",
    )
    assert "/tmp/ba-docs" in prompt
    assert "Documentation Context" in prompt
    assert "Do not modify any files" in prompt


def test_build_diagnosis_prompt_without_docs_path():
    """Diagnosis prompt excludes docs phase when docs_path is None."""
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="TypeError: Cannot read properties",
        sentry_context="Stack trace here...",
        jira_description="Users report crash",
        repo_name="billing-service",
        docs_path=None,
    )
    assert "Phase 2" not in prompt
    assert "Business Documentation Research" not in prompt
    # Phase 1 still present
    assert "Do not modify any files" in prompt


def test_parse_affected_repos_single():
    """Returns list with single repo when only one is listed."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Root Cause\nSomething broke\n\n"
        "## Affected Repos\n"
        "- billing-service: Fix the handler\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["billing-service"]


def test_parse_affected_repos_multiple():
    """Returns multiple repos when diagnosis lists them."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Root Cause\nEvent schema mismatch\n\n"
        "## Affected Repos\n"
        "- billing-service: Add null check in EventHandler\n"
        "- payment-api: Fix event schema in Publisher\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert "billing-service" in result
    assert "payment-api" in result
    assert len(result) == 2


def test_parse_affected_repos_missing_section():
    """Falls back to primary repo when Affected Repos section is missing."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = "## Root Cause\nSomething broke\n\n## Risk\nLow"
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["billing-service"]


def test_parse_affected_repos_filters_invalid():
    """Ignores repos not in available_repos list."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n"
        "- billing-service: Fix handler\n"
        "- nonexistent-repo: Fix something\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["billing-service"]


def test_parse_affected_repos_trusts_diagnosis():
    """If diagnosis lists only a different repo, fix only that repo (not the Sentry target)."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n"
        "- payment-api: Fix the publisher\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["payment-api"]
    assert "billing-service" not in result


def test_parse_affected_repos_table_format():
    """Parses Affected Repos when Claude outputs a markdown table instead of bullet list."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n\n"
        "| Repository | What needs to change |\n"
        "|------------|---------------------|\n"
        "| **`payment-api`** (`@acme/emb`) | Fix `RedisClient.unlinkKeys()` |\n"
        "| **`billing-service`** | **No code change needed** — picks up fix via dependency |\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["payment-api"]
    assert "billing-service" not in result


def test_parse_affected_repos_table_format_both_need_changes():
    """Both repos need changes in table format."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n\n"
        "| Repository | What needs to change |\n"
        "|------------|---------------------|\n"
        "| **`billing-service`** | Fix event handler |\n"
        "| **`payment-api`** | Fix event publisher |\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert "billing-service" in result
    assert "payment-api" in result
    assert len(result) == 2


# Verbatim from reports/PROJ-32996/02-diagnosis.md lines 83-89
REAL_DIAGNOSIS_DEV_32996 = (
    "## Root Cause\n\nThe **deployed** version of `RedisClient.unlinkKeys()` in `@acme/emb`\n\n"
    "## Affected Repos\n\n"
    "| Repository | What needs to change |\n"
    "|------------|---------------------|\n"
    "| `payment-api` | Commit and publish the batching fix in `RedisClient.unlinkKeys()` |\n"
    "| `billing-service` | Bump `@acme/emb` dependency version to pick up the fix |\n"
)


def test_parse_affected_repos_real_proj_32996():
    """Regression: real PROJ-32996 diagnosis — both repos returned (neither says 'no code change')."""
    from services.prompt_builders import parse_affected_repos

    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
    }
    result = parse_affected_repos(REAL_DIAGNOSIS_DEV_32996, "billing-service", repos_config)
    assert "payment-api" in result
    assert "billing-service" in result
    assert len(result) == 2


def test_parse_affected_repos_sentry_name_alias():
    """Regression PROJ-33130: diagnosis says 'notification-service' but config
    maps NOTIFICATION-SERVICE -> core-api."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n\n"
        "- **notification-service** — Needs a new npm version published "
        "from current HEAD (the code fix already exists in commit 464d95d)\n"
    )
    repos_config = {
        "NOTIFICATION-SERVICE": {"repo": "core-api", "lang": "python"},
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
    }
    result = parse_affected_repos(diagnosis, "acme-job-requests-backend", repos_config)
    assert "core-api" in result


def test_parse_affected_repos_direct_repo_name_still_works():
    """Existing behavior: direct repo name in diagnosis still matches."""
    from services.prompt_builders import parse_affected_repos

    diagnosis = (
        "## Affected Repos\n"
        "- billing-service: Fix handler\n"
    )
    repos_config = {
        "BILLING-SERVICE": {"repo": "billing-service", "lang": "typescript"},
        "CORE-API": {"repo": "core-api", "lang": "python"},
    }
    result = parse_affected_repos(diagnosis, "billing-service", repos_config)
    assert result == ["billing-service"]


def test_extract_sections_with_preamble():
    """_extract_sections ignores preamble text before first ## heading."""
    from services.prompt_builders import _extract_sections

    text = (
        "Some preamble insight text...\n\n"
        "---\n\n"
        "## Root Cause\nThe actual root cause\n\n"
        "## Risk\nLow\n\n"
        "## Documentation Context\nNo relevant docs found\n"
    )
    sections = _extract_sections(text)
    assert "Root Cause" in sections
    assert sections["Root Cause"] == "The actual root cause"
    assert "Documentation Context" in sections
    assert "preamble" not in str(sections.values())


def test_build_fix_prompt_with_affected_repos_section():
    """build_fix_prompt extracts standard sections even when Affected Repos is present."""
    from services.prompt_builders import build_fix_prompt

    diagnosis = (
        "## Root Cause\nMissing null check\n\n"
        "## Affected Files\n- src/service.ts\n\n"
        "## Similar Patterns at Risk\nNone\n\n"
        "## Proposed Fix\nAdd null check\n\n"
        "## Risk\nLow\n\n"
        "## Affected Repos\n- billing-service: Fix service\n"
    )
    prompt = build_fix_prompt(diagnosis, "billing-service")
    assert "Missing null check" in prompt
    assert "src/service.ts" in prompt
    assert "Add null check" in prompt


# Verbatim from reports/PROJ-33130/02-diagnosis.md Affected Repos section
REAL_DIAGNOSIS_DEV_33130_AFFECTED = (
    "## Affected Repos\n\n"
    "- **notification-service** — Needs a new npm version published from current HEAD "
    "(the code fix already exists in commit `464d95d`)\n\n"
    "*(acme-job-requests-backend only needs a dependency version bump in package.json "
    "to consume the new ETRB version — no code changes required)*\n"
)

REPOS_CONFIG_DEV_33130 = {
    "NOTIFICATION-SERVICE": {"repo": "core-api", "lang": "python"},
    "Acme-JOB-REQUESTS-BACKEND": {"repo": "acme-job-requests-backend", "lang": "typescript"},
    "PAYMENT-API-BACKEND": {"repo": "payment-api", "lang": "typescript"},
}


def test_parse_affected_repos_real_proj_33130():
    """Regression PROJ-33130: diagnosis says 'notification-service' which is a
    Sentry project name, should resolve to 'core-api' via repos_config alias map."""
    from services.prompt_builders import parse_affected_repos

    result = parse_affected_repos(
        REAL_DIAGNOSIS_DEV_33130_AFFECTED, "acme-job-requests-backend", REPOS_CONFIG_DEV_33130,
    )
    assert "core-api" in result
    # acme-job-requests-backend is mentioned but says "no code changes required"
    assert "acme-job-requests-backend" not in result


def test_build_diagnosis_prompt_with_attachments():
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="Boom", sentry_context="ctx", jira_description="desc",
        repo_name="billing-service",
        attachment_paths=["/abs/reports/PROJ-1/attachments/shot.png"],
    )
    assert "Ticket attachments" in prompt
    assert "/abs/reports/PROJ-1/attachments/shot.png" in prompt


def test_build_diagnosis_prompt_without_attachments_has_no_section():
    from services.prompt_builders import build_diagnosis_prompt

    prompt = build_diagnosis_prompt(
        error_title="Boom", sentry_context="ctx", jira_description="desc",
        repo_name="billing-service",
    )
    assert "Ticket attachments" not in prompt
