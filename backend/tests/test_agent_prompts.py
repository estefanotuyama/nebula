import contextlib
import hashlib
import json
from pathlib import Path
from typing import Any, cast

from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition

from app.agents.compactor import COMPACTOR_SYSTEM_PROMPT, compactor_agent
from app.agents.composer.agent import composer_agent
from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.deps import AppDeps, ToolAvailability
from app.agents.doctrine.projections import (
    COMPOSER_SURVIVING_TAGS,
    COMPOSER_TEACHING_TIER,
    TUTOR_OPERATIONAL_TIER,
    TUTOR_SURVIVING_TAGS,
)
from app.agents.doctrine.rules import RULES_BY_TAG
from app.agents.illustrator.agent import illustrator_agent
from app.agents.illustrator.prompts import ILLUSTRATOR_SYSTEM_PROMPT
from app.agents.planner.agent import planner_agent
from app.agents.planner.prompts import PLANNER_SYSTEM_PROMPT
from app.agents.tutor.agent import tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.core.config import settings

PROMPTING_STANDARD = (Path(__file__).parents[2] / "docs" / "PROMPTING.md").read_text()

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
REASONING_SECTIONS = tuple(section for section in REQUIRED_SECTIONS if section not in {"tools", "recap"})
# The Compactor is a reasoning-off role with no tools (§3): recap stays, tool policy is dropped.
COMPACTOR_SECTIONS = tuple(section for section in REQUIRED_SECTIONS if section != "tools")


def test_tutor_prompt_snapshot_and_structure() -> None:
    assert _digest(TUTOR_SYSTEM_PROMPT) == (
        "286d37bcdeae6ab7e7c83f14f394675ebb9880aaf8338a2c56758b9836740ca3"
    )
    # Raised from 2 000 by decisions 1-2 and the thread-summary evidence line, which bought the
    # snapshot's three behavioral fields their first owner (C1), then to 2 250 by the <tools>
    # source_policy clause, which bought the field that decides whether the learner's own deck
    # reaches the lesson its first owner too. Spec §3's "~1.5-2k" is an approximation; 2.5k would be
    # drift, not an overage, and is a spec conversation instead.
    _assert_prompt_contract(TUTOR_SYSTEM_PROMPT, token_budget=2_250)


def test_composer_prompt_snapshot_and_structure() -> None:
    assert _digest(COMPOSER_SYSTEM_PROMPT) == (
        "30a64507440742207b71fd3dadb5685e830dd9f0e6a9e8a7a08ea81dba6b32aa"
    )
    _assert_prompt_contract(COMPOSER_SYSTEM_PROMPT, token_budget=8_000)


def test_illustrator_prompt_snapshot_and_structure() -> None:
    assert _digest(ILLUSTRATOR_SYSTEM_PROMPT) == (
        "e1e1218708c6a05341eaf7fae3f1c1d0d619987a1f8f2211290477cdd9760e3a"
    )
    _assert_prompt_contract(
        ILLUSTRATOR_SYSTEM_PROMPT,
        token_budget=2_800,
        sections=REASONING_SECTIONS,
    )
    # Reasoning role (effort high): no recency-scaffolding recap (PROMPTING.md §3).
    assert "<recap>" not in ILLUSTRATOR_SYSTEM_PROMPT
    assert "<tools>" not in ILLUSTRATOR_SYSTEM_PROMPT


def test_planner_prompt_snapshot_and_structure() -> None:
    assert _digest(PLANNER_SYSTEM_PROMPT) == (
        "d0408209878bd9c704e8e6938c638061635c86505263e140e9f1feb57ba89ba8"
    )
    _assert_prompt_contract(
        PLANNER_SYSTEM_PROMPT,
        token_budget=4_000,
        sections=REASONING_SECTIONS,
    )
    assert _estimated_tokens(PLANNER_SYSTEM_PROMPT) >= 3_000
    assert "<recap>" not in PLANNER_SYSTEM_PROMPT


def test_compactor_prompt_snapshot_and_structure() -> None:
    assert _digest(COMPACTOR_SYSTEM_PROMPT) == (
        "0e7331f53db302c1bad3918e14ee7b430c9a82bb5cc08bfedab9f427b4b42542"
    )
    _assert_prompt_contract(
        COMPACTOR_SYSTEM_PROMPT,
        token_budget=1_500,
        sections=COMPACTOR_SECTIONS,
    )
    # Model-assisted infrastructure (§3): no tool surface, no product identity.
    assert "<tools>" not in COMPACTOR_SYSTEM_PROMPT
    assert "Nebula" not in COMPACTOR_SYSTEM_PROMPT


def test_a_pinned_block_the_learner_says_failed_them_routes_to_revise_canvas() -> None:
    pin = _tutor_decision_about_pinning()

    assert "revise_canvas" in pin
    assert "instead of appending" in pin, "the failure this closes is a seventh block under the pin"


def test_a_pinned_block_plus_a_new_question_still_routes_to_compose_canvas() -> None:
    """The pin scopes the question; it does not force a rewrite. Rewriting instead of appending here
    is worse than never having wired the pin at all, so the rule must carry both legs."""
    pin = _tutor_decision_about_pinning()

    assert "compose_canvas" in pin
    assert "does not contain" in pin, "the new-question leg needs its own observable, not a mood"
    assert "scope only" in pin, "a pin present is not by itself a reason to revise"
    assert "both readings fit, append" in pin, "the ambiguous case needs the safe default named"


def test_the_one_owner_table_names_an_owner_for_the_behavioral_snapshot_fields() -> None:
    table = PROMPTING_STANDARD.split("## 2. ")[1].split("\n## ")[0]
    owning_rows = [row for row in table.splitlines() if row.startswith("|") and "interaction_signals" in row]

    assert len(owning_rows) == 1, "exactly one surface owns reacting to the snapshot's behavior fields"
    assert all(field in owning_rows[0] for field in ("pinned_block", "thread_summary"))
    assert "Tutor" in owning_rows[0]


def test_composer_definition_of_done_covers_both_brief_modes() -> None:
    success = COMPOSER_SYSTEM_PROMPT.split("<success>")[1].split("</success>")[0]
    # The revise brief's envelope is exactly its focus set and apply_canvas_patch rejects appending.
    assert "revise" in success
    assert "mode" in success
    assert "three-to-eight" in success


def test_compose_canvas_cannot_express_a_revise_brief() -> None:
    """compose_canvas appends and the Composer's gate rejects every replace under an append, so a
    revise brief here is a run that can only end failed. The schema is where that becomes impossible."""
    compose = _tutor_tool("compose_canvas")

    assert "revise" not in json.dumps(compose.parameters_json_schema), (
        "offering a revise mode here offers a run the Composer's append gate can only end failed"
    )
    # The docstring must stop promising a brief field that does not exist (C4).
    assert "neighborhood" not in (compose.description or "")


def test_the_brief_tells_the_model_what_its_evidence_and_shape_fields_mean() -> None:
    """source_policy decides whether the learner's own deck reaches the lesson at all. A field with
    no description is a field the Tutor fills in by guessing."""
    brief = _tutor_tool("compose_canvas").parameters_json_schema["properties"]

    for field in ("source_policy", "depth", "style_contract", "plan_item"):
        assert brief[field].get("description"), f"{field} reaches the model with no semantics at all"
    assert "strict_sources" in brief["source_policy"]["description"]


def test_the_tutor_prompt_says_who_chooses_whether_the_deck_reaches_the_lesson() -> None:
    tools = TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0]

    assert "source_policy" in tools
    assert all(value in tools for value in ("grounded", "strict_sources", "general_knowledge"))
    assert "pages already reach the Composer" not in TUTOR_SYSTEM_PROMPT, (
        "the pages reach the Composer only under a policy the Tutor picks; stating it as a fact is false"
    )


def test_no_prompt_advertises_an_insert_no_agent_can_reach() -> None:
    """InsertAfterOperation is implemented and unit-tested, and no agent path can produce one."""
    assert "insert" not in TUTOR_SYSTEM_PROMPT
    patch = _composer_tool("apply_canvas_patch")
    assert "insert" not in (patch.description or "")


def test_the_prompting_standard_describes_the_roster_and_tools_that_ship() -> None:
    for stale in ("compose_section", "update_memory"):
        assert stale not in PROMPTING_STANDARD, f"{stale} is not a tool any agent exposes"
    assert settings.tutor.settings["thinking"] == "medium"
    assert settings.composer.settings["thinking"] == "medium"
    assert "models with reasoning off" not in PROMPTING_STANDARD


def _tutor_tool(name: str) -> ToolDefinition:
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(deps, "tool_availability", ToolAvailability(has_topic=True, has_source=True))
    return next(tool for tool in _provider_tool_defs(tutor_agent, deps) if tool.name == name)


def _composer_tool(name: str) -> ToolDefinition:
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    return next(tool for tool in _provider_tool_defs(composer_agent, deps) if tool.name == name)


def test_doctrine_projections_preserve_their_tagged_rules() -> None:
    assert set(TUTOR_SURVIVING_TAGS) <= RULES_BY_TAG.keys()
    assert set(COMPOSER_SURVIVING_TAGS) <= RULES_BY_TAG.keys()
    assert all(tag in TUTOR_OPERATIONAL_TIER for tag in TUTOR_SURVIVING_TAGS)
    assert all(tag in COMPOSER_TEACHING_TIER for tag in COMPOSER_SURVIVING_TAGS)
    assert 600 <= _estimated_tokens(TUTOR_OPERATIONAL_TIER) <= 900
    assert 4_500 <= _estimated_tokens(COMPOSER_TEACHING_TIER) <= 6_000


class _StopProbe(Exception):
    """Abort a probe run once the tool surface has been captured."""


def _provider_tool_defs(agent: Any, deps: Any) -> list[ToolDefinition]:
    captured: list[AgentInfo] = []

    def capture(_messages: Any, info: AgentInfo) -> Any:
        captured.append(info)
        raise _StopProbe

    with contextlib.suppress(_StopProbe):
        agent.run_sync("probe", deps=deps, model=FunctionModel(capture))
    assert len(captured) == 1, f"{agent.name}: expected exactly one model call before capture"
    return [*captured[0].function_tools, *captured[0].output_tools]


def _typeless_union_members(schema: object) -> list[object]:
    """Union/allOf members that OpenAI/Gemini strict mode rejects: no 'type' and no '$ref'."""
    hits: list[object] = []
    if isinstance(schema, dict):
        for keyword in ("anyOf", "oneOf", "allOf"):
            for member in schema.get(keyword, []):
                if isinstance(member, dict) and "type" not in member and "$ref" not in member:
                    hits.append(member)
        for value in schema.values():
            hits += _typeless_union_members(value)
    elif isinstance(schema, list):
        for item in schema:
            hits += _typeless_union_members(item)
    return hits


def test_provider_tool_schemas_are_strict_safe() -> None:
    # AppDeps is inspected for its tool surface only; no tool runs before _StopProbe, so the tutor
    # needs just tool_availability (its FilteredToolset reads it at enumeration) and the composer none.
    tutor_deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(tutor_deps, "tool_availability", ToolAvailability(has_topic=True, has_source=True))
    composer_deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))

    surfaces = {
        "tutor": _provider_tool_defs(tutor_agent, tutor_deps),
        "composer": _provider_tool_defs(composer_agent, composer_deps),
        "planner": _provider_tool_defs(planner_agent, None),
        "illustrator": _provider_tool_defs(illustrator_agent, None),
        "compactor": _provider_tool_defs(compactor_agent, None),
    }

    # Guard against silently losing output-tool coverage (the gap that let the bug ship).
    composer_tools = {tool.name for tool in surfaces["composer"]}
    assert "composition_complete" in composer_tools

    for agent_name, tools in surfaces.items():
        for tool in tools:
            schema = tool.parameters_json_schema
            assert not _typeless_union_members(schema), (
                f"{agent_name}.{tool.name}: typeless strict union member in {schema}"
            )
            assert not _contains_array_bound(schema), (
                f"{agent_name}.{tool.name}: array bound rejected under strict mode"
            )


def test_agents_are_stateless_module_singletons_with_typed_deps() -> None:
    assert tutor_agent.model is None
    assert composer_agent.model is None
    assert planner_agent.model is None
    assert illustrator_agent.model is None
    assert tutor_agent.deps_type is AppDeps
    assert composer_agent.deps_type is AppDeps
    assert planner_agent.deps_type is type(None)
    assert illustrator_agent.deps_type is type(None)


def _assert_prompt_contract(
    prompt: str,
    *,
    token_budget: int,
    sections: tuple[str, ...] = REQUIRED_SECTIONS,
) -> None:
    positions = [prompt.index(f"<{section}>") for section in sections]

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


def _tutor_decision_about_pinning() -> str:
    """Decision 1 with its wrapping collapsed, so assertions read the rule and not its line breaks."""
    decisions = TUTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0]
    return " ".join(decisions.split("\n1. ")[1].split("\n2. ")[0].split())


def _digest(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()


def _estimated_tokens(value: str) -> int:
    return (len(value) + 3) // 4


def test_remember_note_states_the_key_format_and_the_upsert_identity() -> None:
    """concept_key is joined to PlanItem.item_key, which the Planner is bound to emit as English
    snake_case. A key the Tutor picked in the learner's language never matches, and because the
    upsert identity is (scope, concept_key, kind) it forks a second note instead of updating one."""
    description = _tutor_tool("remember_note").description or ""

    assert "snake_case" in description
    assert "English" in description, "the key is an identifier; the Study's language does not reach it"
    assert "item_key" in description, "the key the boost joins against has to be nameable"
    assert all(field in description for field in ("scope", "concept_key", "kind"))
    assert "duplicate" in description, "a drifting key is a silent fork, not a failed write"


def test_the_composer_is_told_that_its_grounding_may_be_a_subset_of_the_deck() -> None:
    """The pack truncates at a token budget. A Composer told only that it is limited to its pages
    reports that the deck does not cover chapter 9, honestly and wrongly."""
    evidence = COMPOSER_SYSTEM_PROMPT.split("<evidence>")[1].split("</evidence>")[0]

    assert "omitted" in evidence
    assert "selection" in evidence, "the fix is that the pages are a subset, not that they are few"


def test_the_brief_tells_the_tutor_how_a_page_it_read_by_hand_reaches_the_composer() -> None:
    brief = _tutor_tool("compose_canvas").parameters_json_schema["properties"]

    assert "read_source_pages" in (brief["required_pages"].get("description") or ""), (
        "the recovery path the Tutor prompt names has to be expressible in the brief"
    )
    assert "application" in (brief["grounding"].get("description") or ""), (
        "grounding is filled by the service; a field the model fills and the app discards is a lie"
    )
