# tests/test_metrics.py
import pytest
from pipeline.metrics import TokenUsage, ClaudeResult, PipelineMetrics, estimate_cost


def test_token_usage_add():
    a = TokenUsage(input_tokens=100, output_tokens=50, cache_creation_tokens=10, cache_read_tokens=20)
    b = TokenUsage(input_tokens=200, output_tokens=100, cache_creation_tokens=5, cache_read_tokens=30)
    total = a + b
    assert total.input_tokens == 300
    assert total.output_tokens == 150
    assert total.cache_creation_tokens == 15
    assert total.cache_read_tokens == 50


def test_token_usage_add_default():
    a = TokenUsage()
    b = TokenUsage(input_tokens=100, output_tokens=50)
    total = a + b
    assert total.input_tokens == 100
    assert total.output_tokens == 50


def test_claude_result_fields():
    usage = TokenUsage(input_tokens=100, output_tokens=50)
    result = ClaudeResult(text="hello", token_usage=usage, model="claude-sonnet-4-6")
    assert result.text == "hello"
    assert result.model == "claude-sonnet-4-6"
    assert result.token_usage.input_tokens == 100


def test_pipeline_metrics_total_tokens():
    m = PipelineMetrics()
    m.token_usage["diagnosis"] = TokenUsage(input_tokens=1000, output_tokens=500)
    m.token_usage["fix"] = TokenUsage(input_tokens=2000, output_tokens=800)
    total = m.total_tokens()
    assert total.input_tokens == 3000
    assert total.output_tokens == 1300


def test_pipeline_metrics_total_tokens_empty():
    m = PipelineMetrics()
    total = m.total_tokens()
    assert total.input_tokens == 0
    assert total.output_tokens == 0


def test_pipeline_metrics_total_duration():
    m = PipelineMetrics()
    m.started_at = 100.0
    m.finished_at = 612.5
    assert m.total_duration() == 612.5 - 100.0


def test_estimate_cost():
    usage = TokenUsage(
        input_tokens=10000,
        output_tokens=5000,
        cache_creation_tokens=2000,
        cache_read_tokens=8000,
    )
    pricing = {
        "claude-sonnet-4-6": {
            "input": 3.0,
            "output": 15.0,
            "cache_write": 3.75,
            "cache_read": 0.3,
        }
    }
    cost = estimate_cost(usage, "claude-sonnet-4-6", pricing)
    # (10000 * 3.0 + 5000 * 15.0 + 2000 * 3.75 + 8000 * 0.3) / 1_000_000
    # = (30000 + 75000 + 7500 + 2400) / 1_000_000 = 0.1149
    assert cost == pytest.approx(0.1149)


def test_estimate_cost_unknown_model():
    usage = TokenUsage(input_tokens=100)
    cost = estimate_cost(usage, "unknown-model", {})
    assert cost is None


from pipeline.formatters import format_metrics_report, format_metrics_slack


def test_format_metrics_slack():
    m = PipelineMetrics(model="claude-sonnet-4-6")
    m.started_at = 0.0
    m.finished_at = 512.5
    m.stage_timings = {"diagnosis": 192.0, "fix": 285.0}
    m.token_usage["diagnosis"] = TokenUsage(input_tokens=18200, output_tokens=8100, cache_read_tokens=15200)
    m.token_usage["fix"] = TokenUsage(input_tokens=10200, output_tokens=4350)

    pricing = {
        "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_write": 3.75, "cache_read": 0.3}
    }
    text = format_metrics_slack(m, pricing)
    assert "claude-sonnet-4-6" in text
    assert "8 minutes" in text and "32" in text
    assert "28,400" in text  # total input
    assert "$" in text


def test_format_metrics_slack_unknown_model():
    m = PipelineMetrics(model="unknown-model")
    m.started_at = 0.0
    m.finished_at = 60.0
    m.token_usage["diagnosis"] = TokenUsage(input_tokens=100, output_tokens=50)

    text = format_metrics_slack(m, {})
    assert "unknown-model" in text
    assert "cost" not in text.lower()


def test_format_metrics_report():
    m = PipelineMetrics(model="claude-sonnet-4-6")
    m.started_at = 0.0
    m.finished_at = 512.5
    m.stage_timings = {"diagnosis": 192.0, "fix": 285.0}
    m.token_usage["diagnosis"] = TokenUsage(input_tokens=18200, output_tokens=8100)
    m.token_usage["fix"] = TokenUsage(input_tokens=10200, output_tokens=4350)

    pricing = {
        "claude-sonnet-4-6": {"input": 3.0, "output": 15.0, "cache_write": 3.75, "cache_read": 0.3}
    }
    text = format_metrics_report("PROJ-123", m, pricing)
    assert "PROJ-123" in text
    assert "Stage Timings" in text
    assert "Token Usage" in text
    assert "diagnosis" in text.lower()
    assert "fix" in text.lower()
