# prompts/__init__.py
"""Prompt loader — reads .md templates from this directory."""
from pathlib import Path

_DIR = Path(__file__).parent


def load(name: str, **kwargs: str) -> str:
    """Load prompts/{name}.md and fill placeholders via str.format()."""
    text = (_DIR / f"{name}.md").read_text()
    return text.format(**kwargs) if kwargs else text
