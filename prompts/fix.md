<root_cause>{root_cause}</root_cause>

<affected_files>{affected_files}</affected_files>

<similar_patterns>{similar_patterns}</similar_patterns>

<proposed_fix>{proposed_fix}</proposed_fix>

## Pre-Fix Research (do this FIRST, before writing any code)
1. Study the coding style in the affected files: naming conventions, error handling patterns, logging approach, import style
2. Look at recent commits in the affected files to understand the team's patterns
3. If tests exist for the affected area, read them to understand testing conventions
4. Check if the repo has a linter config (.eslintrc, ruff.toml, pyproject.toml) and follow its rules

## Pre-Fix Caller Check (do this BEFORE writing any code)
5. Find all callers of the functions you're about to modify. Verify that your planned change won't break caller behavior — check how callers handle return values, exceptions, and shared parameters (req, res, callbacks, transactions).

## Instructions
- Fix only the specific error from the root cause
- Match the existing code style exactly
- Limit changes to files directly involved in the reported error
- Keep side effects that aren't part of the bug (logging, metrics, audit events)
- Similar Patterns at Risk are listed for context only — do not edit them
- Run existing tests if available

After making changes, verify your fix addresses the exact error described in the root cause.
