import hashlib

from app.agents.composer.agent import composer_agent
from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import ComposeBrief
from app.agents.deps import AppDeps
from app.agents.doctrine.projections import (
    COMPOSER_SURVIVING_TAGS,
    COMPOSER_TEACHING_TIER,
    TUTOR_OPERATIONAL_TIER,
    TUTOR_SURVIVING_TAGS,
)
from app.agents.doctrine.rules import RULES_BY_TAG
from app.agents.tutor.agent import tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.agents.tutor.schemas import InspectCanvasArgs, ReviseCanvasArgs
from app.canvas.schemas import PatchCommand

REQUIRED_SECTIONS = (
    "role",
    "priorities",
    "invariants",
    "success",
    "environment",
    "evidence",
    "decisions",
    "tools",
    "conversation",
    "output",
    "recap",
)


def test_tutor_prompt_snapshot_and_structure() -> None:
    assert _digest(TUTOR_SYSTEM_PROMPT) == (
        "3cf5c201ab76723342c24b4cc746b4285f56c93d70c5e7a4a789d99c93cade6a"
    )
    _assert_prompt_contract(TUTOR_SYSTEM_PROMPT, token_budget=2_000)


def test_composer_prompt_snapshot_and_structure() -> None:
    assert _digest(COMPOSER_SYSTEM_PROMPT) == (
        "39ab37ec4e0af0f7acefee749d8225929af7139c3a6f2b32f44e6377c10576e3"
    )
    _assert_prompt_contract(COMPOSER_SYSTEM_PROMPT, token_budget=8_000)


def test_doctrine_projections_preserve_their_tagged_rules() -> None:
    assert set(TUTOR_SURVIVING_TAGS) <= RULES_BY_TAG.keys()
    assert set(COMPOSER_SURVIVING_TAGS) <= RULES_BY_TAG.keys()
    assert all(tag in TUTOR_OPERATIONAL_TIER for tag in TUTOR_SURVIVING_TAGS)
    assert all(tag in COMPOSER_TEACHING_TIER for tag in COMPOSER_SURVIVING_TAGS)
    assert 600 <= _estimated_tokens(TUTOR_OPERATIONAL_TIER) <= 900
    assert 4_500 <= _estimated_tokens(COMPOSER_TEACHING_TIER) <= 6_000


def test_patch_tool_models_are_strict_safe() -> None:
    schemas = (
        PatchCommand.model_json_schema(),
        ComposeBrief.model_json_schema(),
        InspectCanvasArgs.model_json_schema(),
        ReviseCanvasArgs.model_json_schema(),
    )

    assert all(not _contains_array_bound(schema) for schema in schemas)


def test_agents_are_stateless_module_singletons_with_typed_deps() -> None:
    assert tutor_agent.model is None
    assert composer_agent.model is None
    assert tutor_agent.deps_type is AppDeps
    assert composer_agent.deps_type is AppDeps


def _assert_prompt_contract(prompt: str, *, token_budget: int) -> None:
    positions = [prompt.index(f"<{section}>") for section in REQUIRED_SECTIONS]

    assert positions == sorted(positions)
    assert "pt-BR" in prompt
    assert "{{" not in prompt
    assert _estimated_tokens(prompt) <= token_budget


def _contains_array_bound(value: object) -> bool:
    if isinstance(value, dict):
        if "minItems" in value or "maxItems" in value:
            return True
        return any(_contains_array_bound(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_array_bound(item) for item in value)
    return False


def _digest(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()


def _estimated_tokens(value: str) -> int:
    return (len(value) + 3) // 4
