def test_models_registry():
    """MODELS has all expected model IDs and review defaults to opus."""
    from services.models import MODELS

    assert MODELS.opus == "claude-opus-4-8"
    assert MODELS.sonnet == "claude-sonnet-4-6"
    assert MODELS.haiku == "claude-haiku-4-5-20251001"
    assert MODELS.review == MODELS.opus


def test_models_is_frozen():
    """MODELS cannot be modified at runtime."""
    from services.models import MODELS
    import pytest

    with pytest.raises(AttributeError):
        MODELS.opus = "something-else"
