"""Tests for the Stage hierarchy and STAGES registry."""


def test_all_known_roles_in_registry():
    """STAGES has entries for diagnosis, fix, type_check_fix, review."""
    from services.stages import STAGES

    assert set(STAGES.keys()) == {"diagnosis", "fix", "type_check_fix", "review"}


def test_stage_names_match_registry_keys():
    """Each Stage's name attribute equals its key in STAGES."""
    from services.stages import STAGES

    for key, stage in STAGES.items():
        assert stage.name() == key


def test_default_cli_args_only_carry_system_prompt():
    """Stages without overrides return just --system-prompt + value."""
    from services.stages import STAGES

    args = STAGES["diagnosis"].cli_args()
    assert args == ["--system-prompt", STAGES["diagnosis"].system_prompt()]


def test_review_stage_disables_mcp():
    """ReviewStage adds --strict-mcp-config and --mcp-config to its args."""
    from services.stages import STAGES

    args = STAGES["review"].cli_args()
    assert "--strict-mcp-config" in args
    mcp_idx = args.index("--mcp-config")
    assert args[mcp_idx + 1].endswith("empty_mcp_config.json")


def test_fix_stage_does_not_disable_mcp():
    """FixStage uses default cli_args — no MCP flags."""
    from services.stages import STAGES

    args = STAGES["fix"].cli_args()
    assert "--strict-mcp-config" not in args
    assert "--mcp-config" not in args


def test_review_stage_subclasses_stage():
    """Polymorphism: ReviewStage IS-A Stage."""
    from services.stages import ReviewStage, Stage

    assert issubclass(ReviewStage, Stage)
    assert isinstance(ReviewStage(), Stage)


def test_stage_cannot_be_instantiated_directly():
    """Stage is abstract — calling Stage() raises TypeError."""
    import pytest
    from services.stages import Stage

    with pytest.raises(TypeError, match="abstract"):
        Stage()


def test_subclass_missing_name_or_prompt_raises():
    """A subclass that forgets to implement `name` or `system_prompt` cannot be instantiated."""
    import pytest
    from services.stages import Stage

    class IncompleteStage(Stage):
        def name(self) -> str:
            return "incomplete"
        # missing system_prompt

    with pytest.raises(TypeError, match="abstract"):
        IncompleteStage()
