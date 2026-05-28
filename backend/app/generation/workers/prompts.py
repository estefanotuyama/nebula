"""Per-type system-prompt addendums + user-message builder for workers.

The system prompt for a worker is ``WORKER_BASE_PROMPT + addendum-for-type``.
Addendums are deliberately short (~5-15 lines): the Pydantic schema already
encodes most of the shape, so the addendum focuses on judgment that the
schema can't express (when to use which variant, what makes a good item,
the few rules the schema can't enforce).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.generation.workers.base import WORKER_BASE_PROMPT, WorkerContext
from app.learn.schemas import PlannedBlock, PlannedBlockType

# Per-type prompt addendums. Keep each one focused: anything the schema
# already validates does NOT need to be repeated here.
WORKER_ADDENDUM_BY_TYPE: dict[PlannedBlockType, str] = {
    "text": """You are writing a TEXT block.

- `content`: 2-4 sentences of prose. Inline markdown only (**bold**, *italic*, `code`). No headers, no bullet lists, no enumerations — those have their own block types.
- `style`: "lead" ONLY if the brief explicitly marks this as the study's opening paragraph. Otherwise "default".
- Stay in scope of YOUR brief. Do not summarize what sibling blocks cover.
""",
    "callout": """You are writing a CALLOUT block.

Pick `variant` deliberately:
- "definition" — vocabulary the student needs to read on
- "warning" — a pitfall, gotcha, or footgun
- "tip" — a best practice or shortcut
- "example" — one concrete instance
- "info" — neutral context

`content` is at most 2 sentences. If you need more, you are writing prose, not a callout — push that material into a text block. `title` is optional; use it when the callout is itself a named thing (a definition's term, a warning's name).
""",
    "key_points": """You are writing a KEY_POINTS block.

- 3-5 items is the sweet spot; max 7. Each item is ONE short sentence.
- `title` is optional. Use it for overview blocks ("What you'll learn", "Three things to remember"). Skip it for an end-of-section summary that follows directly from the surrounding context.
- `icon` is optional per item; include only if a specific lucide-react icon name clearly fits the point.
""",
    "comparison": """You are writing a COMPARISON block.

Hard constraint the schema can't fully express: every column must share the SAME `dimension` values in the SAME order. Pick dimensions FIRST, then fill columns. If a dimension is the same across all columns, drop it — it doesn't discriminate.

- `layout`: "table" for 3+ columns or 4+ dimensions (dense). "cards" for 2-3 columns with prose-y cell values.
- Aim for 3-5 dimensions. More than 5 means you're listing rather than contrasting.
- Cell values are short (≤ 1 sentence). Long prose belongs in a text block.
""",
    "timeline": """You are writing a TIMELINE block.

- 3-6 ordered steps. A 1-step timeline is a callout; a 7+ step timeline is two timelines.
- `orientation`: "horizontal" for short step labels (good fit for 3-5 steps). "vertical" for longer step descriptions.
- Each step needs `label` (the name) and `description` (what happens). `icon` is optional.
""",
    "diagram": """You are writing a DIAGRAM block.

Diagrams are signposts, not full architectures.
- ≤ 6 nodes, ≤ 10 edges. If you need more, you should be using key_points (for flat lists) or splitting into multiple diagrams (the planner didn't ask for that — stay within one).
- `diagram_type`: "flowchart" (ordered process), "tree" (hierarchy), "graph" (general relationships), "er" (entity-relationship), "cycle" (loop). Pick based on the shape of the relationship.
- Every edge's `from` and `to` must reference an `id` defined in `nodes`. Use the JSON key `from` (not `from_`).
- Node ids are short and slug-like: "client", "auth_server", not full sentences.
""",
    "formula": """You are writing a FORMULA block.

- `latex`: the formula in LaTeX WITHOUT surrounding `$` delimiters.
- `description`: a one-sentence prose explanation of what the formula computes (recommended).
- `variables`: glossary in order of appearance — each entry has `symbol` and `meaning` in plain language.
""",
    "code": """You are writing a CODE block.

- `language`: a syntax-highlighter id ("python", "sql", "typescript", "rust", etc.).
- `code`: the body of the code. No surrounding triple-backticks; no leading/trailing blank lines.
- `title`: optional, e.g. a filename like "binary_search.py".
- `explanation`: optional one-paragraph prose. For multi-step procedures, prefer letting a sibling worked_example carry the reasoning instead of cramming it here.
""",
    "interactive": """You are writing an INTERACTIVE block.

The brief STARTS with the widget name and a colon (e.g. `"slider_chart: walk through..."`). Use that prefix to pick `widget_type` — set the top-level `widget_type` field AND `config.widget_type` to the same value. A mismatch fails validation and the block is dropped. If the brief has no recognized prefix, default to `toggle_comparison` (lowest variance) and shape the content around the brief.

- `slider_chart`: 1-3 numeric `parameters` (each: name, variable, min, max, step, default) and 1-3 `outputs` (each: label, expression in terms of the parameter variable names, optional chart_type). Expressions allow `+ - * / ^`, parens, and the bare functions `log`, `sqrt`, `min`, `max`, `abs`, `floor`, `ceil`, `round`. Do NOT use `Math.` prefix.
- `toggle_comparison`: two tabs, `option_a` and `option_b`, each with `label` and `content`.
- `input_output`: `input_label`, `input_type` ("text" | "number" | "select"; if "select", set `options`), and `cases` listing `input_match`, `output`, `explanation`.
- `step_simulator`: an ordered list of `steps`, each with `state`, `description`, optional `highlight` node-id list.

`title` and `description` are required and short — the description tells the student what to DO with the widget.
""",
    "quiz": """You are writing a QUIZ block.

- `quiz_type`: "multiple_choice" (3-4 options, `correct_answer` = exact text of the correct option), "true_false" (no options, `correct_answer` = "true" or "false"), or "fill_blank" (no options, `correct_answer` = the expected text).
- `options` is required for multiple_choice and forbidden for the other two.
- `explanation` is always required — explain WHY the correct answer is correct, not just that it is.
- Avoid "all of the above" / "none of the above" — they cue the answer without testing recall.
""",
    "analogy": """You are writing an ANALOGY block.

A good analogy maps STRUCTURE between domains, not surface features.
- `base_domain`: a domain the student already understands (postal mail, restaurants, plumbing).
- `target_domain`: what you're explaining.
- `mappings`: concept-by-concept (each entry: `base` → `target`). At least 1, usually 3-5.
- `breaks`: required. Every analogy fails somewhere — name where, so the student doesn't over-extend it.
- `title`: short and concrete, e.g. "TCP as certified mail".
""",
    "worked_example": """You are writing a WORKED_EXAMPLE block.

The point is to make the THINKING observable, not just the answer.
- `problem`: state the question/task.
- `subgoals`: 1-2 subgoals, each with 1-3 ordered `steps`. Beyond 2 subgoals × 3 steps the example is too long — split it or pick a simpler instance.
- Each step has `action` (what to do) and `reasoning` (why it's correct AT THIS STEP, not a generic "this is how the algorithm works").
- `takeaway`: one-sentence generalization the student should keep.
""",
    "misconception": """You are writing a MISCONCEPTION block.

The shape is fixed:
- `wrong`: the common wrong belief, stated plainly. Do NOT strawman — write it as a student who believes it would write it.
- `why_wrong`: WHY the wrong belief is appealing AND why it's incorrect. Both parts matter — naming the appeal is what makes refutational text work.
- `correct`: the correct understanding, stated plainly.
- `title`: a short label for the misconception (not a sentence — a noun phrase).
""",
    "predict_reveal": """You are writing a PREDICT_REVEAL block.

This block is placed BEFORE the explanation it precedes, not after. Its job is to provoke a prediction the student then checks.
- `question`: a counterintuitive question. If the answer is obvious from prior context, this block has no value — pick a harder framing.
- `hint`: optional one-sentence nudge.
- `answer`: the revealed answer with brief reasoning, ≤ 60 words.
""",
}


def build_worker_system_prompt(block_type: PlannedBlockType, language: str) -> str:
    """Compose the worker system prompt: base voice + per-type addendum."""
    addendum = WORKER_ADDENDUM_BY_TYPE[block_type]
    return f"{WORKER_BASE_PROMPT.format(language=language)}\n\n{addendum}"


def _message_field(message: Any, field: str) -> str:
    if isinstance(message, dict):
        return str(message.get(field, ""))
    return str(getattr(message, field, ""))


def _render_transcript(transcript: Sequence[Any]) -> str:
    parts: list[str] = ["[Student intake transcript]"]
    for message in transcript:
        role = _message_field(message, "role").strip()
        content = _message_field(message, "content").strip()
        speaker = "Student" if role == "user" else "Assistant"
        parts.append(f"[{speaker}] {content}")
    return "\n".join(parts)


def build_worker_user_message(plan: PlannedBlock, ctx: WorkerContext) -> str:
    """Build the per-call user message: transcript + study context + brief.

    The brief is the load-bearing part — sibling briefs are included for
    coherence but called out as "do NOT cover their content" so each worker
    stays in its lane.
    """
    parts: list[str] = [_render_transcript(ctx.transcript), ""]

    parts.append("[Study]")
    parts.append(f"  title: {ctx.study_title}")
    parts.append(f"  scope_summary: {ctx.scope_summary}")
    parts.append(f"  core_insight: {ctx.core_insight}")

    if ctx.section_heading is not None:
        parts.append("")
        parts.append("[Section you are rendering into]")
        parts.append(f"  heading: {ctx.section_heading}")
        if ctx.learning_goal:
            parts.append(f"  learning_goal: {ctx.learning_goal}")
        if ctx.concepts:
            parts.append(f"  concepts: {', '.join(ctx.concepts)}")
    else:
        parts.append("")
        parts.append("[You are rendering one block of the study's preamble (opening).]")

    if ctx.sibling_briefs:
        parts.append("")
        parts.append("[Sibling blocks in this group — for coherence; do NOT cover their material]")
        for sibling_type, brief in ctx.sibling_briefs:
            parts.append(f"  - {sibling_type}: {brief}")

    parts.append("")
    parts.append("[Your assignment]")
    parts.append(f"Type: {plan.type}")
    parts.append(f"Brief: {plan.brief}")
    parts.append("")
    parts.append(f"Render exactly ONE {plan.type} block matching the brief. Output valid JSON only.")

    return "\n".join(parts)
