# pipeline/outcomes.py
"""Pipeline outcome vocabulary — the single source for run_pipeline result strings.

Channels import these instead of re-deriving the classification; when a new
outcome is added here, every channel's exit-code / display logic follows.
"""

FIXED = "fixed"
NO_CHANGES = "no_changes"
SKIPPED = "skipped"
SKIPPED_NOT_BACKEND = "skipped_not_backend"
ERROR = "error"

# Outcomes that mean the pipeline run itself failed (deliberate skips and
# empty fixes are results, not failures).
FAILURE_OUTCOMES = (ERROR,)
