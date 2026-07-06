"""Data types and constants for the review module."""
from __future__ import annotations

from dataclasses import dataclass

SEVERITY_ORDER = ["critical", "high", "medium", "low"]
DIMENSION_ORDER = ["logic", "security", "error_handling", "performance", "patterns", "root_cause"]
DIMENSION_LABELS = {
    "logic": "Logic & Correctness",
    "security": "Security",
    "error_handling": "Error Handling",
    "performance": "Performance",
    "patterns": "Pattern Compliance",
    "root_cause": "Root Cause Match",
}


@dataclass
class ReviewFinding:
    dimension: str
    severity: str
    file: str
    line: int | None
    description: str
    model: str = ""


@dataclass
class ReviewResult:
    findings: list[ReviewFinding]
    summary: str
    model: str = ""
