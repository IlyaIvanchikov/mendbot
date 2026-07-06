"""Reviewer class and run_review orchestrator."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import prompts
from services.agent import AgentClient
from services.prompt_builders import extract_json_from_text
from services.review.report import combine_summaries
from services.review.types import ReviewFinding, ReviewResult

logger = logging.getLogger(__name__)


class Reviewer:
    """One reviewer: an AgentClient (routing) + a model name. Knows how to run itself."""

    def __init__(self, agent: AgentClient, model: str):
        self.agent = agent
        self.model = model

    def run(
        self, prompt: str, working_dir: str,
    ) -> tuple[list[ReviewFinding], str, str]:
        """Run this reviewer on a prompt. Returns (findings, summary, actual_model)."""
        result = self.agent.run(
            prompt=prompt,
            working_dir=working_dir,
            timeout=300.0,
            model=self.model,
            role="review",
        )
        data = extract_json_from_text(result.text)
        actual_model = result.model or self.model
        findings = [
            ReviewFinding(
                dimension=f.get("dimension", "logic"),
                severity=f.get("severity", "medium"),
                file=f.get("file", ""),
                line=f.get("line"),
                description=f.get("description", ""),
                model=actual_model,
            )
            for f in data.get("findings", [])
        ]
        return findings, data.get("summary", ""), actual_model


def run_review(
    diff: str,
    diagnosis: str,
    working_dir: str,
    reviewers: list[Reviewer],
) -> ReviewResult:
    """Run review across N reviewers in parallel.

    The first reviewer is the primary — its failure raises. All other reviewers
    degrade gracefully (logged warning, their findings dropped from the result).
    """
    if not reviewers:
        raise ValueError("run_review requires at least one reviewer")

    prompt = prompts.load("review", diff=diff, diagnosis=diagnosis)

    # Single reviewer — synchronous, no thread pool overhead
    if len(reviewers) == 1:
        findings, summary, model = reviewers[0].run(prompt, working_dir)
        return ReviewResult(findings=findings, summary=summary, model=model)

    # Multi-reviewer parallel
    all_findings: list[ReviewFinding] = []
    summaries: dict[str, str] = {}
    models_used: list[str] = []

    with ThreadPoolExecutor(max_workers=len(reviewers)) as pool:
        futures = [pool.submit(r.run, prompt, working_dir) for r in reviewers]

        # Primary — must succeed
        primary_findings, primary_summary, primary_model = futures[0].result()
        all_findings.extend(primary_findings)
        summaries[primary_model] = primary_summary
        models_used.append(primary_model)

        # Rest — graceful degradation
        for reviewer, fut in zip(reviewers[1:], futures[1:]):
            try:
                findings, summary, model = fut.result()
                all_findings.extend(findings)
                summaries[model] = summary
                models_used.append(model)
            except Exception as e:
                logger.warning(f"Reviewer ({reviewer.model}) failed: {e}")

    return ReviewResult(
        findings=all_findings,
        summary=combine_summaries(summaries),
        model=", ".join(models_used),
    )
