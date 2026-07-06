"""Render ReviewResult into markdown for 03b-review.md."""
from __future__ import annotations

from services.review.types import (
    DIMENSION_LABELS,
    DIMENSION_ORDER,
    ReviewFinding,
    ReviewResult,
    SEVERITY_ORDER,
)


def combine_summaries(summaries: dict[str, str]) -> str:
    """Combine per-model summaries into a single markdown string with model labels.

    Order is preserved (insertion order in the dict). Each entry is rendered as
    `**model:** summary`, joined by newlines.
    """
    return "\n".join(f"**{m}:** {s}" for m, s in summaries.items())


def format_review_report(result: ReviewResult) -> str:
    """Format ReviewResult into markdown for 03b-review.md, grouped by dimension then severity."""
    lines = [
        f"**Model:** {result.model}",
        "",
        "## Summary",
        result.summary or "No issues found.",
    ]

    if not result.findings:
        return "\n".join(lines)

    by_dimension: dict[str, dict[str, list[ReviewFinding]]] = {}
    for f in result.findings:
        by_dimension.setdefault(f.dimension, {}).setdefault(f.severity, []).append(f)

    for dimension in DIMENSION_ORDER:
        severities = by_dimension.get(dimension)
        if not severities:
            continue
        label = DIMENSION_LABELS.get(dimension, dimension.capitalize())
        lines.append(f"\n## {label}")
        for severity in SEVERITY_ORDER:
            findings = severities.get(severity)
            if not findings:
                continue
            lines.append(f"### {severity.capitalize()}")
            for f in findings:
                loc = f"`{f.file}:{f.line}`" if f.line is not None else f"`{f.file}`"
                tag = f" [{f.model}]" if f.model else ""
                lines.append(f"- {loc} — {f.description}{tag}")

    return "\n".join(lines)
