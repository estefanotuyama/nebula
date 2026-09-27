import asyncio
import contextlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition

from app.agents.compactor import COMPACTOR_SYSTEM_PROMPT, compactor_agent
from app.agents.composer.agent import composer_agent
from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import CompositionReport
from app.agents.deps import AppDeps, CanvasDigestItem, CanvasRunState, CanvasSectionDigest, ToolAvailability
from app.agents.doctrine.projections import COMPOSER_SURVIVING_TAGS, TUTOR_SURVIVING_TAGS
from app.agents.doctrine.rules import RULES_BY_TAG
from app.agents.illustrator.agent import illustrator_agent
from app.agents.illustrator.prompts import ILLUSTRATOR_SYSTEM_PROMPT
from app.agents.planner.agent import planner_agent
from app.agents.planner.prompts import PLANNER_SYSTEM_PROMPT
from app.agents.tutor.agent import tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.studies.projection import ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE

ARCHITECTURE = (Path(__file__).parents[2] / "docs" / "ARCHITECTURE.md").read_text()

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
COMPACTOR_SECTIONS = tuple(section for section in REQUIRED_SECTIONS if section != "tools")


def test_tutor_prompt_structure() -> None:
    _assert_prompt_contract(TUTOR_SYSTEM_PROMPT)


def test_composer_prompt_structure() -> None:
    _assert_prompt_contract(COMPOSER_SYSTEM_PROMPT)


def test_illustrator_prompt_structure() -> None:
    _assert_prompt_contract(ILLUSTRATOR_SYSTEM_PROMPT, sections=REASONING_SECTIONS)
    assert "<recap>" not in ILLUSTRATOR_SYSTEM_PROMPT
    assert "<tools>" not in ILLUSTRATOR_SYSTEM_PROMPT


def test_planner_prompt_structure() -> None:
    _assert_prompt_contract(PLANNER_SYSTEM_PROMPT, sections=REASONING_SECTIONS)
    assert "<recap>" not in PLANNER_SYSTEM_PROMPT


def test_compactor_prompt_structure() -> None:
    _assert_prompt_contract(COMPACTOR_SYSTEM_PROMPT, sections=COMPACTOR_SECTIONS)
    assert "<tools>" not in COMPACTOR_SYSTEM_PROMPT


def test_the_one_owner_table_names_an_owner_for_the_behavioral_snapshot_fields() -> None:
    table = ARCHITECTURE.split("\n### Every behavior has exactly one owner\n")[1].split("\n#")[0]
    owning_rows = [row for row in table.splitlines() if row.startswith("|") and "interaction_signals" in row]

    assert len(owning_rows) == 1
    assert all(field in owning_rows[0] for field in ("pinned_block", "thread_summary"))
    assert "Tutor" in owning_rows[0]


def test_tutor_tool_exposure_matches_study_state() -> None:
    full_deps = _tutor_probe_deps(has_topic=True, has_source=True)
    minimal_deps = _tutor_probe_deps(has_topic=False, has_source=False)
    full_surface = {tool.name for tool in _provider_tool_defs(tutor_agent, full_deps)}
    minimal_surface = {tool.name for tool in _provider_tool_defs(tutor_agent, minimal_deps)}
    conditional = {
        "mark_coverage",
        "start_lesson",
        "read_source_pages",
        "attach_source_to_topic",
    }

    assert conditional <= full_surface
    assert minimal_surface == full_surface - conditional


def test_compose_canvas_cannot_express_a_revise_brief() -> None:
    compose = _tutor_tool("compose_canvas")

    assert "revise" not in json.dumps(compose.parameters_json_schema), (
        "offering a revise mode here offers a run the Composer's append gate can only end failed"
    )
    assert {"current_learner_request", "fallback_task"}.isdisjoint(
        compose.parameters_json_schema["properties"]
    )


def test_the_brief_tells_the_model_what_its_evidence_and_shape_fields_mean() -> None:
    schema = _tutor_tool("compose_canvas").parameters_json_schema
    brief = schema["properties"]

    for field in (
        "source_policy",
        "depth",
        "style_contract",
        "plan_item",
        "plan_constraints",
        "constraints",
        "focus_blocks",
        "required_pages",
        "grounding",
    ):
        assert brief[field].get("description")
    for policy in ("grounded", "strict_sources", "general_knowledge"):
        assert policy in json.dumps(schema)


def test_revise_canvas_offers_the_tutor_the_same_source_policies_as_a_composition() -> None:
    tool_schema = _tutor_tool("revise_canvas").parameters_json_schema
    schema = json.dumps(tool_schema)

    for policy in ("grounded", "strict_sources", "general_knowledge"):
        assert policy in schema
    revision = tool_schema
    assert set(revision["required"]) == {"block_ids", "source_policy"}
    assert {"prior_context", "fallback_task"} <= set(revision["properties"])
    assert {"requested_changes", "established_context", "current_learner_request"}.isdisjoint(
        revision["properties"]
    )


def test_composer_patch_schema_exposes_authored_blocks_and_per_array_bounds() -> None:
    tool_schema = _composer_tool("apply_canvas_patch").parameters_json_schema
    schema = json.dumps(tool_schema)

    assert "TextBlock" in schema
    for unreachable in ("insert_after", "PlanBlock", "IllustrationBlock", "ImageBlock"):
        assert unreachable not in schema
    assert tool_schema["properties"]["operations"]["minItems"] == 1
    assert tool_schema["properties"]["operations"]["maxItems"] == 3
    append_schema = tool_schema["$defs"]["ComposerAppendOperation"]["properties"]["blocks"]
    assert append_schema["minItems"] == 1
    assert append_schema["maxItems"] == 3


def test_comparison_column_label_is_described_in_composer_patch_schema() -> None:
    schema = _composer_tool("apply_canvas_patch").parameters_json_schema
    assert schema["$defs"]["ComparisonColumn"]["properties"]["label"].get("description")


def test_the_illustration_fallback_cannot_be_a_block_its_own_swap_will_reject() -> None:
    schema = json.dumps(_composer_tool("queue_illustration").parameters_json_schema)

    assert "TextBlock" in schema
    for unusable in ("PlanBlock", "IllustrationBlock", "ImageBlock"):
        assert unusable not in schema


def _tutor_tool(name: str) -> ToolDefinition:
    deps = _tutor_probe_deps(has_topic=True, has_source=True)
    return next(tool for tool in _provider_tool_defs(tutor_agent, deps) if tool.name == name)


def _composer_tool(name: str) -> ToolDefinition:
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    return next(tool for tool in _provider_tool_defs(composer_agent, deps) if tool.name == name)


def _tutor_probe_deps(*, has_topic: bool, has_source: bool) -> AppDeps:
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(
        deps,
        "tool_availability",
        ToolAvailability(topic_id=uuid4() if has_topic else None, has_source=has_source),
    )
    object.__setattr__(deps, "study", SimpleNamespace(canvas_digest=(), canvas_version=1))
    object.__setattr__(deps, "canvas", CanvasRunState(expected_canvas_version=1))
    return deps


def test_doctrine_projections_preserve_their_tagged_rules() -> None:
    assert set(TUTOR_SURVIVING_TAGS) <= RULES_BY_TAG.keys()
    assert set(COMPOSER_SURVIVING_TAGS) <= RULES_BY_TAG.keys()


class _StopProbe(Exception):
    pass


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
    tutor_deps = _tutor_probe_deps(has_topic=True, has_source=True)
    composer_deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))

    surfaces = {
        "tutor": _provider_tool_defs(tutor_agent, tutor_deps),
        "composer": _provider_tool_defs(composer_agent, composer_deps),
        "planner": _provider_tool_defs(planner_agent, None),
        "illustrator": _provider_tool_defs(illustrator_agent, None),
        "compactor": _provider_tool_defs(compactor_agent, None),
    }

    composer_tools = {tool.name for tool in surfaces["composer"]}
    assert "composition_complete" in composer_tools

    for agent_name, tools in surfaces.items():
        for tool in tools:
            schema = tool.parameters_json_schema
            assert not _typeless_union_members(schema), (
                f"{agent_name}.{tool.name}: typeless strict union member in {schema}"
            )
            if agent_name != "composer" or tool.name != "apply_canvas_patch":
                assert not _contains_array_bound(schema), (
                    f"{agent_name}.{tool.name}: unexpected array bound in {schema}"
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
    sections: tuple[str, ...] = REQUIRED_SECTIONS,
) -> None:
    positions: list[int] = []
    for section in sections:
        opening = f"<{section}>"
        closing = f"</{section}>"
        assert prompt.count(opening) == 1
        assert prompt.count(closing) == 1
        assert prompt.index(opening) < prompt.index(closing)
        positions.append(prompt.index(opening))

    assert positions == sorted(positions)
    assert "{{" not in prompt


def _contains_array_bound(value: object) -> bool:
    if isinstance(value, dict):
        if "minItems" in value or "maxItems" in value:
            return True
        return any(_contains_array_bound(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_array_bound(item) for item in value)
    return False


def _estimated_tokens(value: str) -> int:
    return (len(value) + 3) // 4


def test_remember_note_exposes_typed_identity_fields() -> None:
    schema = _tutor_tool("remember_note").parameters_json_schema
    fields = schema["properties"]

    assert set(schema["required"]) == {"scope", "kind", "concept_key", "observation", "basis"}
    assert fields["scope"]["enum"] == ["user", "topic"]
    assert fields["concept_key"]["minLength"] == 1
    assert "preference" in fields["kind"]["enum"]


def test_the_brief_tells_the_tutor_how_a_page_it_read_by_hand_reaches_the_composer() -> None:
    compose = _tutor_tool("compose_canvas")
    brief = compose.parameters_json_schema["properties"]

    assert brief["required_pages"].get("description")
    assert brief["grounding"].get("description")


def test_the_briefs_audience_and_focus_fields_reach_the_tutor_with_semantics() -> None:
    compose = _tutor_tool("compose_canvas")
    brief = compose.parameters_json_schema["properties"]

    assert brief["focus_blocks"].get("description")
    assert brief["plan_item"].get("description")
    audience = _resolve(compose.parameters_json_schema, brief["audience"])
    assert audience["properties"]["language"].get("description")
    assert audience["properties"]["level"].get("description")


def _resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    ref = node.get("$ref")
    if ref is None:
        return node
    target: Any = schema
    for step in cast(str, ref).removeprefix("#/").split("/"):
        target = target[step]
    return cast(dict[str, Any], target)


def test_composer_illustration_audience_fields_are_described() -> None:
    tool = _composer_tool("queue_illustration")
    audience = tool.parameters_json_schema["$defs"]["IllustrationAudience"]["properties"]
    request = tool.parameters_json_schema["$defs"]["IllustrationRequest"]

    assert audience["language"].get("description")
    assert audience["level"].get("description")
    assert request["properties"]["intuition"].get("description")
    assert request["properties"]["alt_text"].get("description")
    assert request["properties"]["schema_version"]["const"] == 1


def test_the_tool_schema_reserve_covers_the_tutors_real_tool_surface() -> None:
    all_tools = _tutor_probe_deps(has_topic=True, has_source=True)
    fewest = _tutor_probe_deps(has_topic=False, has_source=False)

    for label, deps in (("every tool", all_tools), ("no Topic and no Source", fewest)):
        measured = _tool_surface_tokens(_provider_tool_defs(tutor_agent, deps))
        assert measured <= ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE, (
            f"the Tutor's surface with {label} estimates {measured} tokens against a reserve of "
            f"{ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE}"
        )

    ids = tuple(uuid4() for _ in range(60))
    object.__setattr__(
        all_tools,
        "study",
        SimpleNamespace(
            canvas_digest=tuple(
                CanvasDigestItem(
                    id=block_id,
                    position=position,
                    type="text",
                    revision=1,
                    status="active",
                    section=None,
                    semantic_label=f"Block {position}",
                )
                for position, block_id in enumerate(ids)
            ),
            canvas_version=60,
            pinned_block=None,
        ),
    )
    prepared = _provider_tool_defs(tutor_agent, all_tools)
    assert _tool_surface_tokens(prepared) <= ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE
    for name in ("inspect_canvas", "revise_canvas"):
        schema = next(tool.parameters_json_schema for tool in prepared if tool.name == name)
        assert set(schema["properties"]["block_ids"]["items"]["enum"]) == {str(value) for value in ids}

    all_tools.canvas.queued_illustration_ids.append(uuid4())
    for name in ("inspect_canvas", "revise_canvas"):
        schema = next(
            tool.parameters_json_schema
            for tool in _provider_tool_defs(tutor_agent, all_tools)
            if tool.name == name
        )
        assert "enum" not in schema["properties"]["block_ids"]["items"]


def test_collapsed_canvas_does_not_narrow_historical_id_access() -> None:
    deps = _tutor_probe_deps(has_topic=False, has_source=False)
    object.__setattr__(
        deps,
        "study",
        SimpleNamespace(
            canvas_digest=(
                CanvasSectionDigest(
                    start_position=0,
                    end_position=59,
                    section="Earlier lesson",
                    block_count=60,
                    block_types=("text",),
                    semantic_labels=("Earlier material",),
                ),
                CanvasDigestItem(
                    id=uuid4(),
                    position=60,
                    type="text",
                    revision=1,
                    status="active",
                    section="Recent lesson",
                    semantic_label="Recent material",
                ),
            ),
            canvas_version=61,
            pinned_block=None,
        ),
    )
    for name in ("inspect_canvas", "revise_canvas"):
        schema = next(
            tool.parameters_json_schema
            for tool in _provider_tool_defs(tutor_agent, deps)
            if tool.name == name
        )
        assert "enum" not in schema["properties"]["block_ids"]["items"]


async def test_canvas_id_schemas_are_isolated_between_concurrent_studies() -> None:
    async def capture_for(block_id: UUID) -> set[str]:
        deps = _tutor_probe_deps(has_topic=False, has_source=False)
        object.__setattr__(
            deps,
            "study",
            SimpleNamespace(
                canvas_digest=(
                    CanvasDigestItem(
                        id=block_id,
                        position=0,
                        type="text",
                        revision=1,
                        status="active",
                        section=None,
                        semantic_label="Own block",
                    ),
                ),
                canvas_version=1,
                pinned_block=None,
            ),
        )
        seen: list[set[str]] = []

        def capture(_messages: Any, info: AgentInfo) -> ModelResponse:
            seen.extend(
                set(tool.parameters_json_schema["properties"]["block_ids"]["items"]["enum"])
                for tool in info.function_tools
                if tool.name in {"inspect_canvas", "revise_canvas"}
            )
            return ModelResponse(parts=[TextPart("Done.")])

        await tutor_agent.run("probe", deps=deps, model=FunctionModel(capture))
        assert len(seen) == 2 and seen[0] == seen[1]
        return seen[0]

    first_id, second_id = uuid4(), uuid4()
    first, second = await asyncio.gather(capture_for(first_id), capture_for(second_id))
    assert first == {str(first_id)}
    assert second == {str(second_id)}
    base_schemas: list[dict[str, Any]] = []

    def capture_base(_messages: Any, info: AgentInfo) -> ModelResponse:
        base_schemas.extend(
            tool.parameters_json_schema
            for tool in info.function_tools
            if tool.name in {"inspect_canvas", "revise_canvas"}
        )
        return ModelResponse(parts=[TextPart("Done.")])

    await tutor_agent.run(
        "probe",
        deps=_tutor_probe_deps(has_topic=False, has_source=False),
        model=FunctionModel(capture_base),
    )
    assert len(base_schemas) == 2
    assert all("enum" not in schema["properties"]["block_ids"]["items"] for schema in base_schemas)


def test_a_collapsed_digest_section_does_not_carry_block_ids() -> None:
    assert "id" not in CanvasSectionDigest.model_fields


def _tool_surface_tokens(tools: list[ToolDefinition]) -> int:
    return sum(
        _estimated_tokens(
            json.dumps(
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.parameters_json_schema,
                },
                separators=(",", ":"),
            )
        )
        for tool in tools
    )


def test_the_only_composer_authored_field_in_the_tutors_report_is_named_as_a_claim() -> None:
    assert "addressed_objectives" not in CompositionReport.model_fields
    serialized = CompositionReport(
        status="completed",
        block_ids=(),
        canvas_version=1,
        failures=(),
        claimed_objectives=("Taught the objective.",),
    ).model_dump_json()
    assert "claimed_objectives" in serialized
    receipt_derived = {"status", "block_ids", "canvas_version", "failures"}
    assert receipt_derived < set(CompositionReport.model_fields)
