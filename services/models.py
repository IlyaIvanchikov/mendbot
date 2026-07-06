# services/models.py
"""Model constants registry — single source of truth for Claude model IDs."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Models:
    opus: str = "claude-opus-4-8"
    sonnet: str = "claude-sonnet-4-6"
    haiku: str = "claude-haiku-4-5-20251001"
    review: str = "claude-opus-4-8"  # review always uses the best model


MODELS = Models()
