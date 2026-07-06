# pipeline/metrics.py
"""Data models for tracking token usage, costs, and pipeline performance metrics."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TokenUsage:
    """Tracks token consumption for a single Claude API call."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_tokens: int = 0
    cache_read_tokens: int = 0

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_creation_tokens=self.cache_creation_tokens + other.cache_creation_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
        )


@dataclass
class ClaudeResult:
    """Result from a Claude API call, including text output and token usage."""

    text: str
    token_usage: TokenUsage
    model: str


@dataclass
class PipelineMetrics:
    """Aggregated metrics for an entire pipeline run."""

    model: str = ""
    started_at: float = 0.0
    finished_at: float = 0.0
    stage_timings: dict[str, float] = field(default_factory=dict)
    token_usage: dict[str, TokenUsage] = field(default_factory=dict)

    def total_tokens(self) -> TokenUsage:
        """Sum token usage across all stages."""
        total = TokenUsage()
        for usage in self.token_usage.values():
            total = total + usage
        return total

    def total_duration(self) -> float:
        """Total wall-clock duration in seconds."""
        return self.finished_at - self.started_at


def estimate_cost(
    usage: TokenUsage, model: str, pricing: dict,
) -> float | None:
    """Estimate USD cost for token usage given a pricing dict.

    Returns None if the model is not found in the pricing dict.
    """
    # Strip context window suffix (e.g. "claude-opus-4-7[1m]" → "claude-opus-4-7")
    base_model = model.split("[")[0] if "[" in model else model
    rates = pricing.get(base_model) or pricing.get(model)
    if rates is None:
        return None
    return (
        usage.input_tokens * rates["input"]
        + usage.output_tokens * rates["output"]
        + usage.cache_creation_tokens * rates["cache_write"]
        + usage.cache_read_tokens * rates["cache_read"]
    ) / 1_000_000
