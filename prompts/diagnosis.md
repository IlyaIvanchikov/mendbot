<error>{error_title}</error>

<sentry_context>{sentry_context}</sentry_context>

<jira>
<description>{jira_description}</description>
<comments>{jira_comments}</comments>
</jira>

## Pre-Analysis (do this FIRST, before writing any diagnosis)
1. Review Jira comments carefully — they may contain discussion, additional context, root cause analysis, or links to related work
2. Analyze all data provided in the Sentry context — stack trace, request body, headers, breadcrumbs, tags
3. Read the source files referenced in the stack trace and error
4. Find all callers of the affected functions — trace upstream to understand how the broken code is reached. The root cause may be in a different repository — you have access to all of them
5. Find similar patterns in the codebase — how is this type of operation handled elsewhere?
6. Check existing test coverage for the affected area — what do tests cover, what do they miss?

{docs_phase}

{attachments_section}

## Then Diagnose (using both code analysis AND documentation context)
1. **What broke** — the immediate error
2. **Why it broke** — trace the data flow backwards: where does the problematic value come from? Which function passes it? Which API/DB call provides it?
3. **Root cause** — the actual origin of the problem
4. **Why it wasn't caught** — missing validation, no test coverage, etc.
5. **Similar patterns at risk** — are there other places in the codebase with the same vulnerability? (informational only — these will NOT be fixed in this pass)

### Unreachable Code Sanity Check
If your analysis concludes that the erroring code path is "unreachable" or "should never fire" with the current code — stop and reconsider. Sentry captured a real event, so the path IS reachable. Your analysis is incomplete. Common blind spots:
- Empty collections causing loops to be skipped entirely (zero iterations → no results populated)
- Callers that bypass the expected entry point (direct DB triggers, queue retries, cron jobs)
- Race conditions between async operations (record deleted between check and use)
- Previous code versions that were deployed when the error occurred — check git blame / recent commits
Go back to step 2 and trace alternative paths until you find one that reproduces the Sentry evidence.

## Respond With These Sections
## Root Cause
## Data Flow
## Affected Files
## Similar Patterns at Risk
## Proposed Fix
## Risk
(Low / Medium / High with explanation)
## Documentation Context
## Affected Repos
(List ALL repositories that need code changes to fix this bug. Use the exact git repository directory name — e.g. `payment-api`, NOT the package name like `@acme/emb`. For each, state the repo name and what needs to change. If only `{repo_name}` is affected, list just that one. If a repo only needs a dependency version bump but no code change, do NOT list it.)

This is a read-only analysis. Do not modify any files.
