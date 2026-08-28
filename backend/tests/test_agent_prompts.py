import contextlib
import hashlib
import json
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition

from app.agents.compactor import COMPACTOR_SYSTEM_PROMPT, compactor_agent
from app.agents.composer.agent import composer_agent
from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import CompositionReport
from app.agents.deps import AppDeps, CanvasSectionDigest, ToolAvailability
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
from app.canvas.service import NEIGHBORHOOD_BLOCK_LIMIT, QUICK_BLOCK_LIMIT
from app.core.config import settings
from app.studies.projection import ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE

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
        "1038023b403eedcbce6a1cc3a69e1d2692a1175ff6b8a4d27cfee2c04f7b365f"
    )
    # Raised from 2 000 by decisions 1-2 and the thread-summary evidence line, which bought the
    # snapshot's three behavioral fields their first owner (C1), then to 2 250 by the <tools>
    # source_policy clause, which bought the field that decides whether the learner's own deck
    # reaches the lesson its first owner too, and now to 2 300 by 30 tokens that put the quick-block
    # cap and its recovery on the only surface allowed to state a wall (PROMPTING.md §1, which uses
    # this very cap as its example), and now to 2 350 by 45 tokens that tell the only role which reads
    # the conversation to write the learner's language down. Nothing else can: §3 puts language in
    # user memory, and until this clause the Planner, Composer and Compactor were each pinned to a
    # literal naming no language. Spec §3's "~1.5-2k" is an approximation; 2.5k would be drift, not
    # an overage, and is a spec conversation instead. Now 2 450 by 123 tokens for the two
    # receipts-derived shapes this role alone reads and no rule owned: what a failed or partial
    # CompositionReport means (<success>, decision 3, <output>) and that a collapsed canvas-digest
    # section carries no block id (<evidence>). That left ~10 tokens of headroom, so the next rule here
    # is the spec conversation, not another bump -- and the revision-routing fix held the number: it
    # cost 4 net, because decision 3 gave up its revision trigger to pay for the count <tools> gained.
    # The remaining 7 named open loops as live continuity so the Compactor and this line would stop
    # contradicting each other; the ceiling is spent. Now past it: decision 3 owns the lesson-start
    # triple (current_assignment, empty canvas, no learner message) that had no teaching owner.
    # Now 2 550: teaching a plan item had to outrank generic compose, because compose_canvas only
    # appends and nothing deletes. The first-lesson exception (this Study's current_assignment
    # composes here; do not start_lesson) fits in the same ceiling. Now past it: decision 9 names
    # when to mark_coverage, the trigger the ranked list never owned.
    _assert_prompt_contract(TUTOR_SYSTEM_PROMPT, token_budget=2_600)


def test_composer_prompt_snapshot_and_structure() -> None:
    assert _digest(COMPOSER_SYSTEM_PROMPT) == (
        "062898eb1fc937871d75f2ed8ecf9e6b78936d28f87fec87e038bed046e278f1"
    )
    _assert_prompt_contract(COMPOSER_SYSTEM_PROMPT, token_budget=8_000)


def test_illustrator_prompt_snapshot_and_structure() -> None:
    assert _digest(ILLUSTRATOR_SYSTEM_PROMPT) == (
        "c1d7600687364b9ad72a0a6d5aad40632f932043ee209fce18421199e6b45246"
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
        "df8967a894297a23edc427bfd4b0c1644e0ffec8324be4660c9066450ccc404f"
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
        "41968b1d73868ace64f26c9a9198096e6496890e2297d4583e812b36773342a1"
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


def test_current_assignment_on_an_empty_canvas_with_no_message_owns_the_turn() -> None:
    """Start lesson creates a run with no user message and injects current_assignment. Until a
    decision owned that triple, the first lesson could ask what the learner wanted or author a
    generic segment. FunctionModel cannot lock the choice, so the prompt is the owner."""
    lesson_start = _tutor_decision(3)
    interaction = _tutor_decision(2)
    learner_asks = _tutor_decision(5)
    numbered = TUTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]

    assert "current_assignment" in lesson_start
    assert "empty" in lesson_start, "the gate is the empty canvas, not a mood about teaching"
    assert "no learner message" in lesson_start
    assert "compose_canvas" in lesson_start
    assert "ask" in lesson_start, "the failure this closes is a first lesson that interviews instead"

    assert "correct: false" in interaction
    assert "owns that turn" in interaction
    assert "asks" in learner_asks
    assert "composition brief" in learner_asks

    assert numbered.index("correct: false") < numbered.index("current_assignment"), (
        "an interaction still owns a no-message turn when it applies"
    )
    assert numbered.index("current_assignment") < numbered.index("If the learner asks for a coherent"), (
        "a learner ask still owns the turn when there is a message"
    )


def test_teaching_a_plan_item_does_not_compose_onto_the_planning_study() -> None:
    """compose_canvas only appends and nothing deletes, so a plan-item lesson composed onto the
    planning Study cannot be taken back. Decision 4 used to match 'lesson' before 9-10, so 'Accept
    this and teach me the first item' appended teaching onto the plan; start_lesson may also have
    opened a second Study. FunctionModel scripts the tool choice, so the prompt is the owner."""
    plan_item = _tutor_decision(4)
    generic = _tutor_decision(5)
    numbered = TUTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    tools = " ".join(TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    compose = _tutor_tool("compose_canvas").description or ""

    assert "start_lesson" in plan_item
    assert "adopt_plan" in plan_item, "a draft plan has no Topic until adopt; start_lesson is filtered"
    assert "plan item" in plan_item
    assert "compose_canvas" in plan_item
    assert "planning canvas" in plan_item, (
        "the unrecoverable surface is this canvas, not a mood about teaching"
    )

    assert "composition brief" in generic
    assert "not a plan item" in generic, "without this, 'lesson' still matches teach-me-the-first-item"

    assert numbered.index("teach a plan item") < numbered.index("If the learner asks for a coherent"), (
        "the plan-item route has to outrank the generic composition brief"
    )
    assert numbered.index("teach a plan item") < numbered.index("When a learner's goal needs"), (
        "draft/adopt still sits below; the failure was compose matching first, not a missing plan rule"
    )
    assert tools.index("start_lesson") < tools.index("compose_canvas"), (
        "cross-tool routing that names compose first is how a contractor still briefs a lesson here"
    )
    assert "Do not use it" in compose
    assert "plan item" in compose
    assert "nothing deletes" in compose, (
        "the append-only tool has to say the wrong append cannot be taken back"
    )


def test_first_lesson_on_an_assigned_study_does_not_relaunch() -> None:
    """Start lesson mints a Study and injects current_assignment into an empty, no-message run.
    Decision 3 owns that turn as compose_canvas. After the planning-canvas fix, <tools> sent every
    plan-item teaching to start_lesson and compose_canvas forbade teaching a plan item on this Study,
    so the same turn launched a duplicate. Decision 4 still fired start_lesson for this Study's
    assignment because the when-not lived in the docstring. FunctionModel scripts the tool choice,
    so the ranked list has to name the exception the way <tools> already does."""
    lesson_start = _tutor_decision(3)
    plan_item = _tutor_decision(4)
    tools = " ".join(TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    compose = _tutor_tool("compose_canvas").description or ""
    start = _tutor_tool("start_lesson").description or ""

    assert "compose_canvas" in lesson_start
    assert "start_lesson" in lesson_start, "the failure this closes is a first lesson that relaunches"

    assert "current_assignment" in plan_item, (
        "a contractor executing decisions 1-11 never opens the docstring; the ranked rule has to "
        "name the exception the way <tools> already does"
    )

    assert "Teaching a plan item routes to start_lesson" not in tools, (
        "unqualified, that ranking outranks decision 3 on the first-lesson turn"
    )
    assert "current_assignment" in tools, (
        "the exception has to name the snapshot field the first-lesson turn is gated on"
    )
    assert tools.index("current_assignment") < tools.index("start_lesson") < tools.index("compose_canvas"), (
        "launching a different item still outranks generic compose; this Study's assignment is the exception"
    )

    assert "planning" in compose, "the when-not is the planning Study, not this Study's assignment"
    assert "on this Study" not in compose, "that when-not forbids composing the first lesson here"

    assert "Do not use it" in start, "a tool with no when-not-to-call gets called anyway"
    assert "already" in start, "the when-not is this Study already being that lesson, not a Topic mood"


def test_the_one_owner_table_names_an_owner_for_the_behavioral_snapshot_fields() -> None:
    table = PROMPTING_STANDARD.split("## 2. ")[1].split("\n## ")[0]
    owning_rows = [row for row in table.splitlines() if row.startswith("|") and "interaction_signals" in row]

    assert len(owning_rows) == 1, "exactly one surface owns reacting to the snapshot's behavior fields"
    assert all(field in owning_rows[0] for field in ("pinned_block", "thread_summary"))
    assert "Tutor" in owning_rows[0]


def test_compactor_and_tutor_share_one_open_loop_definition() -> None:
    """PROMPTING.md §2: a summary carries no pending request. The Compactor writes open_loops
    so the Tutor can continue; the Tutor is their only reader. One prompt treating those items
    as still-waiting work and the other as closed is two definitions of the same field."""
    owner = next(
        row
        for row in PROMPTING_STANDARD.split("## 2. ")[1].split("\n## ")[0].splitlines()
        if row.startswith("|") and "thread_summary" in row
    )
    assert "no pending request" in owner, "the normative reaction is the Tutor's, not an application gloss"

    tutor_summary = next(
        line
        for line in TUTOR_SYSTEM_PROMPT.split("<evidence>")[1].split("</evidence>")[0].split("- ")
        if "thread summary" in line
    )
    tutor_summary = " ".join(tutor_summary.split())
    compactor_open_loops = " ".join(
        COMPACTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0].split("5. ")[1].split()
    )

    for surface, text in (("Tutor", tutor_summary), ("Compactor", compactor_open_loops)):
        lowered = text.lower()
        assert "open loop" in lowered, f"{surface} must name the field its counterpart writes or reads"
        assert "pending request" in lowered, f"{surface} must deny the reading PROMPTING.md forbids"
        assert "continuity" in lowered, (
            f"{surface} must keep open loops live as context; 'never answer' alone reads as closed"
        )
    assert "raised but not resolved" not in COMPACTOR_SYSTEM_PROMPT, (
        "that phrase is a still-waiting ask, which the Tutor is told never to answer"
    )


def test_compactor_open_loops_qualifies_carry_and_omit() -> None:
    """Carry-every and do-not-record-an-ask fight unless one decision names both sides. The
    invariant kept every still-open loop; decision 5 dropped pending asks; nothing showed what
    belongs. Unqualified, an unanswered ask in the folded window is both continuity not to lose
    and a pending request not to record."""
    invariants = " ".join(COMPACTOR_SYSTEM_PROMPT.split("<invariants>")[1].split("</invariants>")[0].split())
    decision_5 = " ".join(
        COMPACTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0].split("5. ")[1].split()
    )

    carry_in_invariants = "every still-open loop" in invariants.lower()
    omit_in_decision = "do not record an ask" in decision_5.lower()
    assert not (carry_in_invariants and omit_in_decision), (
        "carry-every in <invariants> and do-not-record-an-ask in decision 5 sit unqualified "
        "next to each other"
    )

    assert "open loop" in decision_5.lower()
    assert "pending request" in decision_5.lower()
    assert "continuity" in decision_5.lower()
    assert "do not record an ask" in decision_5.lower()
    assert decision_5.count("→") >= 2, (
        "a contrastive pair has to show a loop that belongs and an ask that does not"
    )
    assert "open_loops" in decision_5
    assert "not an open loop" in decision_5.lower()


def test_composer_definition_of_done_covers_both_brief_modes() -> None:
    success = COMPOSER_SYSTEM_PROMPT.split("<success>")[1].split("</success>")[0]
    # The revise brief's envelope is exactly its focus set and apply_canvas_patch rejects appending.
    assert "revise" in success
    assert "mode" in success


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

    for field in ("source_policy", "depth", "style_contract", "plan_item", "constraints"):
        assert brief[field].get("description"), f"{field} reaches the model with no semantics at all"
    assert "strict_sources" in brief["source_policy"]["description"]


def test_the_tutor_prompt_says_who_chooses_whether_the_deck_reaches_the_lesson() -> None:
    tools = TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0]
    policy = next(sentence for sentence in tools.replace("\n", " ").split(".") if "source_policy" in sentence)

    assert "source_policy" in tools
    assert all(value in tools for value in ("grounded", "strict_sources", "general_knowledge"))
    assert "revise_canvas" in policy, (
        "naming only the brief leaves the rewrite path as the application-inferred policy it used to be"
    )
    assert "pages already reach the Composer" not in TUTOR_SYSTEM_PROMPT, (
        "the pages reach the Composer only under a policy the Tutor picks; stating it as a fact is false"
    )


def test_the_tutor_prompt_says_who_chooses_whether_the_deck_reaches_the_planner() -> None:
    tools = TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0]
    planner = next(sentence for sentence in tools.replace("\n", " ").split(".") if "Planner" in sentence)

    assert "source_ids" in planner
    assert "reach the Planner on their own" not in TUTOR_SYSTEM_PROMPT, (
        "the pages reach the Planner only for the ready source_ids the Tutor passes; "
        "stating it as a fact is false"
    )


def test_revise_canvas_offers_the_tutor_the_same_source_policies_as_a_composition() -> None:
    """The only in-place edit used to omit source_policy and infer grounded from citations."""
    schema = json.dumps(_tutor_tool("revise_canvas").parameters_json_schema)
    description = _tutor_tool("revise_canvas").description or ""

    assert "source_policy" in schema
    assert "strict_sources" in schema
    assert "source_policy" in description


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


def test_the_composer_patch_schema_cannot_express_an_operation_or_block_it_may_not_commit() -> None:
    """Three of the canvas union's members are unconditionally illegal for the Composer: insert_after
    is reachable by no agent path, a plan block is reserved to the plan projection, and a directly
    authored illustration commits active with no svg -- a permanent "Illustration unavailable" with
    none of the fallback the mandatory-fallback contract promises. Offering them buys a turn spent on
    a patch the service rejects, or a defect it accepts."""
    schema = json.dumps(_composer_tool("apply_canvas_patch").parameters_json_schema)

    assert "TextBlock" in schema, "the guard below must not pass because the tool vanished"
    for unreachable in ("insert_after", "PlanBlock", "IllustrationBlock", "ImageBlock"):
        assert unreachable not in schema, f"{unreachable} is offered and unconditionally rejected"


def test_the_illustration_fallback_cannot_be_a_block_its_own_swap_will_reject() -> None:
    """A plan-typed fallback fails apply_patch at swap time, fails the source-ref retry too, and ends
    as a failed job over a placeholder still marked pending. The startup sweep re-dispatches only
    queued and running jobs, so the learner keeps "Preparing an intuition illustration…" forever."""
    schema = json.dumps(_composer_tool("queue_illustration").parameters_json_schema)

    assert "TextBlock" in schema, "the fallback must still accept a real teaching block"
    for unusable in ("PlanBlock", "IllustrationBlock", "ImageBlock"):
        assert unusable not in schema, f"a {unusable} fallback strands the placeholder pending"


def test_no_composer_surface_offers_the_block_with_no_supplying_path() -> None:
    """GroundingPage carries source_ref, title and content; no path routes an ingested source asset
    into a brief. A menu entry for image can therefore only be filled by inventing a url."""
    assert "image" not in COMPOSER_SYSTEM_PROMPT, (
        "doctrine forbids fabricating an image reference, and fabrication is the only way to author one"
    )


def test_the_composer_is_told_what_the_briefs_shape_and_policy_fields_mean() -> None:
    """Sub-agents receive brief.model_dump_json(), and Field(description=...) does not survive it. The
    descriptions on ComposeBrief reach the Tutor as compose_canvas's schema and never reach the
    Composer, so the prompt is the only surface that can own them."""
    rules = COMPOSER_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]

    for field in ("depth", "block_count", "constraints", "style_contract", "plan_item", "level"):
        assert field in rules, f"{field} arrives as raw JSON with nothing saying it binds"
    assert "general_knowledge" in rules, "a rewrite may arrive under general_knowledge and no rule named it"


def test_a_strict_brief_is_not_told_to_teach_outside_the_deck() -> None:
    """Decision 7 forbids unsupported supplemental under strict_sources. PED-COMPLETE-01 is
    concatenated after it and, unqualified, tells the Composer to teach a prerequisite the brief
    does not contain. Recency-sensitive models read that line last, so a learner who asked to stay
    inside the deck can still get a general-knowledge fill."""
    decisions = COMPOSER_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    doctrine = COMPOSER_SYSTEM_PROMPT.split("<teaching_doctrine>")[1].split("</teaching_doctrine>")[0]
    complete = " ".join(
        next(chunk for chunk in doctrine.split("PED-") if chunk.startswith("COMPLETE-01 —")).split()
    )

    assert "strict_sources" in decisions
    assert "unsupported supplemental" in decisions
    assert COMPOSER_SYSTEM_PROMPT.index("unsupported supplemental") < COMPOSER_SYSTEM_PROMPT.index(
        "PED-COMPLETE-01"
    )
    if "teach the smallest prerequisite" not in complete:
        return
    after_gap = complete.split("teach the smallest prerequisite", 1)[1]
    assert "strict_sources" in after_gap, (
        "the gap-filling line is what recency-sensitive models read last; without naming the "
        "policy it still tells a strict brief to teach outside the deck"
    )
    assert "not a block to author" in after_gap, (
        "naming the policy without forbidding the ungrounded fill still licenses it"
    )


def test_the_last_word_of_doctrine_yields_to_the_briefs_shape() -> None:
    """Decision 1 binds depth and block_count. Doctrine is concatenated after it, and PED-ACTIVE-01
    / VIS-VARIETY-01 still tell the Composer to place an active move and break prose runs. Recency-
    sensitive models read those lines last, so depth=quick and a three-block envelope still get a
    substantial lesson."""
    decisions = COMPOSER_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    doctrine = COMPOSER_SYSTEM_PROMPT.split("<teaching_doctrine>")[1].split("</teaching_doctrine>")[0]

    assert "depth" in decisions
    assert "quick" in decisions
    assert "block_count" in decisions
    assert COMPOSER_SYSTEM_PROMPT.index("**block_count**") < COMPOSER_SYSTEM_PROMPT.index(
        "<teaching_doctrine>"
    )

    markers = [
        doctrine.rfind(needle)
        for needle in (
            "include an active move",
            "Avoid more than two text blocks",
            "one active move that produces useful evidence",
            "When the brief asks for depth, add layers",
            "End a major section with",
        )
        if needle in doctrine
    ]
    assert markers, "doctrine no longer contains the over-authoring instructions this guards"
    after = " ".join(doctrine[max(markers) :].split())
    assert "quick" in after, (
        "the last word of doctrine is what recency-sensitive models read; without naming "
        "depth=quick it still tells a tight brief to author a substantial arc"
    )
    assert "block_count" in after, (
        "naming depth without the envelope still licenses padding to a complete lesson"
    )
    assert "not a block to author" in after, (
        "naming the fields without forbidding the extra block still licenses it"
    )


def test_the_composers_definition_of_done_uses_the_briefs_envelope_not_a_constant() -> None:
    """A Tutor asking for three-to-four blocks was contradicted by the definition of done in the very
    next sentence."""
    success = COMPOSER_SYSTEM_PROMPT.split("<success>")[1].split("</success>")[0]

    assert "block_count" in success
    assert "three-to-eight" not in success


def test_the_planner_is_told_its_grounding_may_be_a_subset_of_the_deck() -> None:
    """_attach_planner_grounding fills PlanBrief.grounding with page text under no owning rule, and
    the pack truncates at a token budget. A plan snapshot is versioned and permanent, so "the deck has
    no chapter on X" inferred from a truncation artifact outlives every lesson taught from it."""
    evidence = PLANNER_SYSTEM_PROMPT.split("<evidence>")[1].split("</evidence>")[0]

    assert "grounding" in evidence, "the brief's page text reaches the Planner under no rule at all"
    assert "selection" in evidence, "the fix is that the pages are a subset, not that they are few"
    assert "omitted" in evidence


def _tutor_tool(name: str) -> ToolDefinition:
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(deps, "tool_availability", ToolAvailability(topic_id=uuid4(), has_source=True))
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
    object.__setattr__(tutor_deps, "tool_availability", ToolAvailability(topic_id=uuid4(), has_source=True))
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


def _tutor_decision(n: int) -> str:
    """Decision n with wrapping collapsed, so assertions read the rule and not its line breaks."""
    numbered = TUTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    after = numbered.split(f"\n{n}. ", 1)[1]
    nxt = f"\n{n + 1}. "
    body = after.split(nxt, 1)[0] if nxt in after else after
    return " ".join(body.split())


def _tutor_decision_about_pinning() -> str:
    return _tutor_decision(1)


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


def test_inspect_canvas_names_the_landing_neighborhood_not_the_whole_canvas() -> None:
    """neighborhood() returns at most NEIGHBORHOOD_BLOCK_LIMIT blocks ending at the landing
    point. Telling the Composer it has seen what the canvas already teaches licenses a repeat
    of an opening heading or an earlier misconception sitting twelve blocks up."""
    description = " ".join((_composer_tool("inspect_canvas").description or "").split())
    tools = " ".join(COMPOSER_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    overclaim = "what the canvas already teaches"

    assert "ten" in description, (
        f"the cap of {NEIGHBORHOOD_BLOCK_LIMIT} is a mechanic of this tool and had no owner"
    )
    assert "lands" in description, "the read ends where this segment lands, not at the document start"
    assert overclaim not in description
    assert overclaim not in tools


def test_the_brief_tells_the_tutor_how_a_page_it_read_by_hand_reaches_the_composer() -> None:
    compose = _tutor_tool("compose_canvas")
    brief = compose.parameters_json_schema["properties"]
    description = compose.description or ""
    provide = description.split("This tool only")[0]

    assert "read_source_pages" in (brief["required_pages"].get("description") or ""), (
        "the recovery path the Tutor prompt names has to be expressible in the brief"
    )
    assert "application" in (brief["grounding"].get("description") or ""), (
        "grounding is filled by the service; a field the model fills and the app discards is a lie"
    )
    assert "required_pages" not in provide, (
        "a pin the provide-list never asks for is a pin a following Tutor leaves empty"
    )
    assert "read_source_pages" in description, (
        "the application-attaches sentence has to name the recovery the provide-list never asked for"
    )


def test_the_tutor_prompt_states_the_quick_block_cap_and_where_the_third_one_goes() -> None:
    """PROMPTING.md §1 makes this cap its example of a wall the prompt names "only so the model doesn't
    fight the wall". The only surface that mentioned it was the error raised on hitting it."""
    tools = " ".join(TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    quick = tools.split("Quick blocks")[1]

    assert "two" in quick, f"the cap of {QUICK_BLOCK_LIMIT} is a wall the Tutor is never told about"
    assert "compose_canvas" in quick, "a wall with no route around it is a wall the model argues with"


def test_quick_block_says_when_not_to_call_it_and_drops_the_build_phase_vocabulary() -> None:
    """ "starter" is phase-02's name for the original five block types, and the whitelist is seven. It
    reached the model on the one Tutor tool whose misuse bypasses the Composer's teaching doctrine."""
    description = _tutor_tool("quick_block").description or ""

    assert "starter" not in description
    assert "Do not use it" in description, "the tool that most needs a when-not-to-call had none"


def test_illustrator_prompt_does_not_offer_soft_fill_as_a_mark() -> None:
    """Soft fills measure ~1.2:1 on the illustration panel. Offering them as the fill of the
    accent ramp (fill, soft fill, stroke) shipped unreadably faint marks."""
    environment = " ".join(
        ILLUSTRATOR_SYSTEM_PROMPT.split("<environment>")[1].split("</environment>")[0].split()
    )
    decisions = " ".join(ILLUSTRATOR_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0].split())

    assert "soft fill" not in environment
    assert "never a mark" in environment
    assert "never a soft wash" in decisions


def test_the_illustrators_packing_check_names_a_width_that_exists() -> None:
    """ "fits the safe width" checked against a value defined in no prompt, schema or document, so
    nothing tied an authored unit to a rendered pixel: a 220-unit viewBox was stretched 2.14x on the
    canvas and its 16-unit label measured 40px, larger than the page's 36px h1."""
    decisions = " ".join(ILLUSTRATOR_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0].split())

    assert "safe width of 440 units" in decisions
    assert "one pixel" in decisions, "a unit with no pixel meaning is what let a 16-unit label reach 40px"
    assert "full-width" not in decisions, "the tier rule leaned on the same undefined width"


def test_the_reserved_language_key_is_on_the_only_surface_that_can_write_it() -> None:
    """Spec §3 puts the learner's language in user memory and only the Tutor sees the conversation, so
    remember_note is the write path and its docstring is where the reserved key has to be nameable."""
    description = _tutor_tool("remember_note").description or ""
    conversation = TUTOR_SYSTEM_PROMPT.split("<conversation>")[1].split("</conversation>")[0]

    assert "language" in description, "the key no other surface can name reaches the model nowhere"
    assert "preference" in description
    assert "language" in conversation, "writing it is routing, and routing belongs to the prompt"


def test_every_role_that_writes_learner_facing_text_knows_what_undetermined_means() -> None:
    """Until the Tutor records one, there is no language to name. The value is data; what to do with
    it is a rule, and it belongs to the same <conversation> rule that already owns the language."""
    for prompt in (
        COMPOSER_SYSTEM_PROMPT,
        PLANNER_SYSTEM_PROMPT,
        COMPACTOR_SYSTEM_PROMPT,
        ILLUSTRATOR_SYSTEM_PROMPT,
    ):
        conversation = prompt.split("<conversation>")[1].split("</conversation>")[0]
        assert "undetermined" in conversation, (
            "a role told to write in the audience language must be told what an undetermined one means"
        )


def test_the_briefs_audience_and_focus_fields_reach_the_tutor_with_semantics() -> None:
    """focus_blocks is required, carries no payload in the digest, and the append path derives the
    grounding scope from it -- so a Tutor guessing at it narrows the deck. language is the field three
    sub-agent prompts pin their output language to; level and relevant_memory are the other two
    audience fields and had no semantics at all."""
    compose = _tutor_tool("compose_canvas")
    brief = compose.parameters_json_schema["properties"]

    assert brief["focus_blocks"].get("description"), "the field with the widest blast radius had none"
    assert "focus" in (compose.description or ""), "the docstring lists what to provide and omitted it"
    provide = (compose.description or "").split("This tool only")[0]
    assert "plan item" in provide, "the docstring lists what to provide and omitted plan_item"
    audience = _resolve(compose.parameters_json_schema, brief["audience"])
    assert audience["properties"]["language"].get("description")
    assert audience["properties"]["level"].get("description")
    assert audience["properties"]["relevant_memory"].get("description")
    language = audience["properties"]["language"].get("description") or ""
    level = audience["properties"]["level"].get("description") or ""
    parent = brief["audience"].get("description") or ""
    assert "application" in language or "application" in parent, (
        "compose_canvas replaces audience from recorded memory; a schema that still asks the Tutor "
        "to set language is a lie"
    )
    assert "replaced" in language or "replaced" in parent
    assert "application" in level, (
        "compose_canvas replaces audience; a schema that still asks the Tutor to choose level is a lie"
    )
    assert "mixed" in level, "the value the application always writes had no owner on this field"
    assert "replaced" in level or "replaced" in parent


def _resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    ref = node.get("$ref")
    if ref is None:
        return node
    target: Any = schema
    for step in cast(str, ref).removeprefix("#/").split("/"):
        target = target[step]
    return cast(dict[str, Any], target)


def test_audience_level_is_not_a_tutor_authored_choice_specialists_honor() -> None:
    """_audience_frame always writes mixed; nothing records a learner level (language has a reserved
    key and a same-turn sync). compose_canvas described how to choose among four values, then replaced
    the object. Sub-agents read brief.model_dump_json(), so that description never reached them, and
    PED-CONCRETE-01 still gated on fluency stated in the brief."""
    compose = _tutor_tool("compose_canvas")
    brief = compose.parameters_json_schema["properties"]
    audience = _resolve(compose.parameters_json_schema, brief["audience"])
    level = audience["properties"]["level"].get("description") or ""
    parent = brief["audience"].get("description") or ""
    dumped = " ".join(COMPOSER_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0].split())
    concrete = next(
        chunk for chunk in COMPOSER_TEACHING_TIER.split("PED-") if chunk.startswith("CONCRETE-01")
    )
    illustration = (
        _composer_tool("queue_illustration")
        .parameters_json_schema["$defs"]["IllustrationAudience"]["properties"]["level"]
        .get("description")
        or ""
    )
    planner = " ".join(PLANNER_SYSTEM_PROMPT.split("<decisions>")[1].split("</decisions>")[0].split())

    assert "mixed" in level
    assert "application" in level
    assert "replaced" in level or "replaced" in parent
    assert "beginner has" not in level
    assert "advanced has fluency" not in level
    assert "level" in dumped
    assert "mixed" in dumped
    assert "nothing records" in dumped
    assert "fluency the Tutor chose" in dumped
    assert "stated in the brief" not in concrete
    assert "mixed" in illustration
    assert "nothing records" in illustration
    assert "audience.level" in planner
    assert "nothing records" in planner
    assert "when the brief contains mixed" not in planner


def test_the_composers_illustration_audience_names_the_convention_it_must_pass_through() -> None:
    """The Composer fills IllustrationAudience out of a brief it received as brief.model_dump_json(),
    where Field(description=...) does not survive. AudienceFrame.language's "undetermined" convention
    reaches the Tutor as compose_canvas's schema and had never reached the role that copies it across,
    so the Illustrator's rule for that literal fired only by luck."""
    tool = _composer_tool("queue_illustration")
    language = tool.parameters_json_schema["$defs"]["IllustrationAudience"]["properties"]["language"]

    assert "undetermined" in (language.get("description") or ""), (
        "the literal the Illustrator branches on is described on no surface the Composer can see"
    )
    assert "audience" in (tool.description or ""), (
        "nothing tells the Composer the drawing's audience is the one the brief already carries"
    )


def test_the_tutor_is_told_that_a_delegated_composition_can_come_back_empty() -> None:
    """CompositionReport.status and its typed failures are derived from receipts and were described to
    nobody. <success> licensed the gap outright: "delegated or committed" is satisfied by a report that
    says failed, which is how a confident handoff to an empty canvas gets written."""
    success = " ".join(TUTOR_SYSTEM_PROMPT.split("<success>")[1].split("</success>")[0].split())
    delegation = _tutor_decision(5)
    output = " ".join(TUTOR_SYSTEM_PROMPT.split("<output>")[1].split("</output>")[0].split())

    assert "delegated" not in success, "delegating is not an outcome; only the report says what landed"
    assert all(status in delegation for status in ("completed", "partial", "failed")), (
        "the decision that owns delegating must own reading what the delegation returned"
    )
    assert "canvas" in output, (
        "an <output> that files a failed composition under orchestration detail contradicts <success>"
    )


def test_the_tool_schema_reserve_covers_the_tutors_real_tool_surface() -> None:
    """ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE is the whole of what the projection budget knows about the tool
    schemas, and nothing measured them. Understating it does not fail loudly: the trim loop keeps turns
    it cannot afford, and the RuntimeError guard fires later than it believes."""
    all_tools = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(all_tools, "tool_availability", ToolAvailability(topic_id=uuid4(), has_source=True))
    fewest = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(fewest, "tool_availability", ToolAvailability(topic_id=None, has_source=False))

    for label, deps in (("every tool", all_tools), ("no Topic and no Source", fewest)):
        measured = _tool_surface_tokens(_provider_tool_defs(tutor_agent, deps))
        assert measured <= ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE, (
            f"the Tutor's surface with {label} estimates {measured} tokens against a reserve of "
            f"{ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE}"
        )


def test_the_tutor_is_told_that_a_collapsed_digest_region_has_no_ids_to_address() -> None:
    """Past CANVAS_COLLAPSE_THRESHOLD blocks, stable runs collapse into CanvasSectionDigest entries and
    their block ids leave the window. inspect_canvas and revise_canvas take ids only and no tool
    resolves a position or a section to one, so a learner pointing at an old block reaches a Tutor with
    no id and, until this rule, no account of why. The section still names what those blocks taught.
    """
    evidence = " ".join(TUTOR_SYSTEM_PROMPT.split("<evidence>")[1].split("</evidence>")[0].split())
    collapsed = [line for line in evidence.split("- ") if "section" in line]

    assert "id" not in CanvasSectionDigest.model_fields, (
        "if a section entry ever carries its ids, this rule is the thing to delete"
    )
    assert len(collapsed) == 1, "the digest's one lossy shape is named nowhere the Tutor reads"
    assert "taught" in collapsed[0], (
        "ids leave; the teaching residue does not. Without this, the section is an opaque count"
    )
    assert "pin" in collapsed[0], (
        "the pin is the only path that still resolves such a block, because the learner knows which"
    )


def _tool_surface_tokens(tools: list[ToolDefinition]) -> int:
    """What the provider actually spends on the tool surface, by the projection's own estimator."""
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


def test_a_rewrite_of_many_blocks_routes_to_revise_canvas_and_not_to_a_composition_brief() -> None:
    """The canvas patch union is append | insert_after | replace and no delete operation exists, so a
    revision mis-routed to compose_canvas leaves the old blocks and duplicates them with no agent-side
    recovery. Decision 3 offered "multi-block revision" the phrase compose_canvas's own docstring uses,
    and <tools> called the other leg "a focused replacement" -- singular."""
    tools = " ".join(TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    delegation = _tutor_decision(5)

    assert "revision" not in delegation, (
        "the decision that routes to a composition brief must not list a revision among its triggers"
    )
    assert "however many they are" in tools, (
        "a routing rule with no count reads as the single-block replacement it used to name"
    )
    assert "nothing deletes" in (_tutor_tool("compose_canvas").description or ""), (
        "the append-only tool has to say the wrong append cannot be taken back"
    )
    assert "delete" not in json.dumps(_composer_tool("apply_canvas_patch").parameters_json_schema), (
        "if a delete operation ever ships, the unrecoverable half of this rule is what to revisit"
    )


def test_the_composer_is_not_told_that_every_constraint_is_a_promise_to_the_learner() -> None:
    """OPENING_HEADING_CONSTRAINT is an app-authored layout instruction appended to brief.constraints
    by _name_an_empty_canvas. A rule calling that channel commitments already made to the learner is
    false about the one string the application puts there, inside a role whose invariants forbid
    revealing internal mechanics in block content."""
    rules = COMPOSER_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    constraints_clause = rules.split("**constraints**")[1].split("**style_contract**")[0]

    assert "application" in constraints_clause, (
        "the channel the application writes to must say the application writes to it"
    )
    assert "commitments already made to the learner" not in constraints_clause, (
        "the false half of the rule is the constraints half, not the style_contract half"
    )
    style = rules.split("**style_contract**")[1].split("Then")[0]
    assert "learner" in style, "style_contract really is a learner commitment and keeps its gloss"


def test_the_only_composer_authored_field_in_the_tutors_report_is_named_as_a_claim() -> None:
    """The application discards every ComposerCompletion field but this one, and the Tutor is told to
    treat tool receipts as current application truth. Riding a model claim inside that receipt under an
    unmarked name is how unverified coverage reaches the learner as verified."""
    assert "addressed_objectives" not in CompositionReport.model_fields, (
        "an unmarked name is the whole defect: the Tutor reads the key, not the class docstring"
    )
    serialized = CompositionReport(
        status="completed",
        block_ids=(),
        canvas_version=1,
        failures=(),
        claimed_objectives=("Taught the objective.",),
    ).model_dump_json()
    assert "claimed_objectives" in serialized, (
        "the marker has to travel in the serialized return, the only form the Tutor ever sees"
    )
    receipt_derived = {"status", "block_ids", "canvas_version", "failures"}
    assert receipt_derived < set(CompositionReport.model_fields), "the receipt-derived fields stay"


def test_mark_coverage_says_when_to_call_it_and_what_covered_means() -> None:
    """The behavior the whole Topic/Plan progression depends on had mechanics and no trigger on the
    ranked list that owns the turn. Spec §192's policy -- covered is taught, not mastery proven, and
    quiz failures are notes -- reached the docstring, so a contractor executing decisions 1-n still
    never called it. Marking every composition covered and never calling it were both defensible."""
    numbered = TUTOR_SYSTEM_PROMPT.split("<decisions>")[1].split("<teaching_doctrine>")[0]
    tools = " ".join(TUTOR_SYSTEM_PROMPT.split("<tools>")[1].split("</tools>")[0].split())
    coverage = _tutor_decision(9)
    description = _tutor_tool("mark_coverage").description or ""

    assert "mark_coverage" in numbered, (
        "the ranked list is what a contractor executing the turn reads; a docstring they never open "
        "is not a trigger"
    )
    assert "mark_coverage" in coverage
    assert "taught" in coverage, "the trigger is that this Study taught the item, not a feeling about it"
    assert "compose" in coverage, "the typical moment is a completed compose for that item"
    assert "quiz" in coverage, (
        "decision 2 already owns a miss; without this, teaching the distinction looks like taught"
    )
    assert numbered.index("correct: false") < numbered.index("mark_coverage"), (
        "a quiz miss still owns the turn; coverage is an after, not a substitute"
    )
    assert numbered.index("compose_canvas for that item") < numbered.index("mark_coverage"), (
        "teaching the item has to happen before marking that it was taught"
    )
    assert numbered.index("mark_coverage") < numbered.index("Write memory"), (
        "Topic progression depends on coverage; memory does not"
    )
    assert "mark_coverage only for the current Topic's existing" in tools, (
        "the when-not is scope: existing items on this Topic, not a new trigger"
    )

    assert "taught" in description, "the trigger is an event in this study, not a feeling about it"
    assert "mastery" in description, "without this, covered is read as the learner having proven it"
    assert "quiz" in description, "the one wrong reason to move coverage needs naming (spec §192)"
    assert "in_progress" in description, (
        "adopt_plan and start_lesson already set it; a tool with no when-not-to-call gets called anyway"
    )
