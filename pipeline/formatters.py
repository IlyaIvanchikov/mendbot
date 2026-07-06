# pipeline/formatters.py
"""Output formatters for pipeline metrics. Each formatter is a pure function
that takes PipelineMetrics and returns a string for a specific output channel."""

from __future__ import annotations

import humanize

from pipeline.metrics import PipelineMetrics, TokenUsage, estimate_cost


def _format_duration(seconds: float) -> str:
    return humanize.precisedelta(seconds)


def _format_number(n: int) -> str:
    return f"{n:,}"


def format_metrics_slack(metrics: PipelineMetrics, pricing: dict) -> str:
    """Short Slack message with emojis."""
    total = metrics.total_tokens()
    duration = metrics.total_duration()
    cost = estimate_cost(total, metrics.model, pricing)

    stage_parts = []
    for name, secs in metrics.stage_timings.items():
        stage_parts.append(f"{name}: {_format_duration(secs)}")
    stages_str = ", ".join(stage_parts) if stage_parts else "N/A"

    lines = [
        f":bar_chart: Metrics (model: {metrics.model})",
        f":stopwatch: Total: {_format_duration(duration)} ({stages_str})",
        (
            f":abcd: Input: {_format_number(total.input_tokens)}"
            f" | Cache read: {_format_number(total.cache_read_tokens)}"
            f" | Cache write: {_format_number(total.cache_creation_tokens)}"
            f" | Output: {_format_number(total.output_tokens)}"
        ),
    ]
    if cost is not None:
        lines.append(f":moneybag: Estimated cost: ${cost:.2f}")

    return "\n".join(lines)


def format_metrics_report(
    ticket_key: str, metrics: PipelineMetrics, pricing: dict,
) -> str:
    """Detailed markdown report for saving to 05-metrics.md."""
    total = metrics.total_tokens()
    duration = metrics.total_duration()
    cost = estimate_cost(total, metrics.model, pricing)

    lines = [
        f"# {ticket_key} — Pipeline Metrics",
        f"**Model:** {metrics.model}",
        f"**Total duration:** {_format_duration(duration)}",
    ]
    if cost is not None:
        lines.append(f"**Estimated cost:** ${cost:.2f}")

    lines += ["", "## Stage Timings", "| Stage | Duration |", "|-------|----------|"]
    for name, secs in metrics.stage_timings.items():
        lines.append(f"| {name} | {_format_duration(secs)} |")

    lines += [
        "", "## Token Usage",
        "| Call | Input | Cache Read | Cache Write | Output |",
        "|------|-------|------------|-------------|--------|",
    ]
    for call_name, usage in metrics.token_usage.items():
        lines.append(
            f"| {call_name} | {_format_number(usage.input_tokens)}"
            f" | {_format_number(usage.cache_read_tokens)}"
            f" | {_format_number(usage.cache_creation_tokens)}"
            f" | {_format_number(usage.output_tokens)} |"
        )
    lines.append(
        f"| **Total** | **{_format_number(total.input_tokens)}**"
        f" | **{_format_number(total.cache_read_tokens)}**"
        f" | **{_format_number(total.cache_creation_tokens)}**"
        f" | **{_format_number(total.output_tokens)}** |"
    )
    lines.append("")

    return "\n".join(lines) + "\n"
