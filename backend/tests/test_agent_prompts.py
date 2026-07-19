import hashlib

from app.agents.composer.agent import composer_agent
from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import ComposeBrief
from app.agents.deps import AppDeps
from app.agents.tutor.agent import tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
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
        "6996093c4a5428f87f34ed556dc568734de321389a52af8ea67ad1b11cc1cf12"
    )
    _assert_prompt_contract(TUTOR_SYSTEM_PROMPT, token_budget=2_000)


def test_composer_prompt_snapshot_and_structure() -> None:
    assert _digest(COMPOSER_SYSTEM_PROMPT) == (
        "a96b854731b233a26b68097ca5c62132b2329d199aecaa53c974897754f24057"
    )
    _assert_prompt_contract(COMPOSER_SYSTEM_PROMPT, token_budget=2_000)


def test_patch_tool_models_are_strict_safe() -> None:
    schemas = (PatchCommand.model_json_schema(), ComposeBrief.model_json_schema())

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
    assert (len(prompt) + 3) // 4 <= token_budget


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
