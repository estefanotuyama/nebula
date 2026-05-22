"""Prompts for section-by-section rendering of a confirmed study outline.

The outline is partitioned into:

- One **preamble** call producing the opening blocks (lead text + overview
  key_points + core-concept definition callout).
- One **section** call per outline section producing the heading + content blocks.

Each call shares a tight system prompt that focuses on prose quality and block
schema compliance for ONE slice — pedagogical structure (ordering, prerequisites,
section colors) is already locked by the outline.
"""

import json
from collections.abc import Sequence
from typing import Any

from app.generation.prompts import BASE_PROMPT, build_topic_user_message

# Topic-only grounding guideline. Replaces the slides-path guideline that's
# baked into BASE_PROMPT. Topic studies have no slide source — `source_slides`
# is optional on every block except `image_ref`, which we don't emit here.
TOPIC_GROUNDING = """## 1. GROUNDING (Non-negotiable)
Every block must be grounded in the topic the student described. Don't fabricate specific data, statistics, or quotes. If the student's request is broad, make pedagogical choices about what to cover and announce them in the lead text. There is no slide source — omit `source_slides` from every block (the field is optional for all non-image blocks)."""

# Slice the per-block reference (block schemas + decision framework + content
# guidelines) out of the existing BASE_PROMPT so section calls share the same
# block-rendering guidance as the slides path. We drop only the global planning
# scaffold (Phases 1-5, opening pattern) — that work is already done by the
# planner and the preamble call.
_BLOCK_REFERENCE_START = BASE_PROMPT.index("# BLOCK TYPES AND SCHEMAS")
BLOCK_REFERENCE = BASE_PROMPT[_BLOCK_REFERENCE_START:].replace("{grounding_guideline}", TOPIC_GROUNDING)

SECTION_BASE_RULES = """\
You are an expert educator writing one slice of a study that another model already structured. Render the assigned slice as high-quality, schema-valid JSON blocks. Do not redesign — render.

## Output Language
Generate ALL student-facing text in: {language}

## Voice
- Write like a great professor who explains well, not a textbook. Confident, direct, "you" language. No hedging, no filler, no exclamatory hype.
- Every abstract concept gets a concrete anchor (specific names, numbers, scenarios) — never vague "consider a scenario".
- Use analogies that map structure, not surface similarity, and state where they break down.
- Keep paragraphs short. Vary block types so the page is scannable.
- Never use phrases like "Prepare yourself", "It's fascinating", "Imagine a magical…". Direct, useful prose.

## Hard rules
- Output strict JSON matching the requested schema. No prose around it.
- Never invent statistics, citations, or quotes. If a number isn't a well-known fact, don't fabricate it.
- Omit `source_slides` from every block — there is no slide source for topic studies.
- Every block must have a unique `id` (e.g. `blk_01`, `blk_02`) and a sequential `order` integer starting at 1 within YOUR slice. The outer pipeline will renumber across slices.

## Per-block size budgets (HARD LIMITS — exceeding wastes tokens and breaks the layout)
- `text.content`: ≤ 80 words. If you need more, you are explaining too much in one block — split into multiple blocks or move detail to a `callout`.
- `callout.content`: ≤ 2 sentences.
- `worked_example.subgoals`: ≤ 2 subgoals, ≤ 3 steps each. The example is a worked one, not a textbook chapter.
- `step_simulator.steps`: ≤ 6 steps. If the algorithm needs more, abstract two adjacent steps together.
- `diagram.nodes`: ≤ 6 nodes; `edges`: ≤ 10 edges. Diagrams are signposts, not full architectures.
- `comparison.columns[].items`: ≤ 5 dimensions per column.
- `quiz.options`: ≤ 4 options.
- `predict_reveal.answer`: ≤ 60 words.
- `key_points.items`: ≤ 5 items.
- `timeline.events`: ≤ 6 events.

## Block reference (allowed types)
heading, text, callout (variants: info, warning, tip, example, definition), key_points, comparison (layout: table | cards), timeline (orientation: horizontal | vertical), diagram (diagram_type: flowchart | tree | graph | er | cycle), formula, code, interactive (widget_type: slider_chart | toggle_comparison | input_output | step_simulator), quiz (quiz_type: multiple_choice | true_false | fill_blank), analogy, worked_example, misconception, predict_reveal.

`text` styles: "default" | "lead". `heading` levels: "1" | "2" | "3". `heading.color` (level 1/2 only): "emerald" | "amber" | "rose" | "cyan" | "violet" | "slate". Level-3 headings use `"color": null`.

Keep markdown inline only (`**bold**`, `*italic*`, `` `code` ``). No headers or bullet lists inside `text.content`.

Do NOT emit `image_ref` blocks (this is a topic study with no slide images)."""

PREAMBLE_TASK = """\
## Your task — render the OPENING preamble

Produce the first 3-4 blocks of the study, in this order:

1. **lead text block** (`type: "text"`, `style: "lead"`) — 2-4 sentences directly framing the topic: what it covers, why it matters, the core problem it helps the student understand. No "imagine a…" openings, no dramatic hooks.

2. **key_points block** titled appropriately in the output language (e.g. "What you'll learn") with 3-5 items previewing the main concepts that the planned sections cover. This is an overview, not a full table of contents.

3. **definition callout** (`type: "callout"`, `variant: "definition"`) for the core technical term IF the topic has one — placed after the overview so vocabulary precedes use. Skip this block if there is no single load-bearing term.

4. (optional) Short `text` block (`style: "default"`) restating the **core insight** as a confident, plain-language statement. Use this only if the core_insight isn't already clear from the lead text.

Do NOT emit any heading, quiz, worked_example, or section-content blocks here — those belong to the section calls."""

SECTION_TASK = """\
## Your task — render ONE section

You will be told which section index to render. For that section ONLY:

1. Emit a **heading** block first using the section's `heading` text and `color` exactly. Level 1 heading.
2. Emit content blocks that teach the section's `concepts`. Use the `suggested_blocks` as a strong recommendation — follow them unless a specific block clearly does not fit. You may add 1-2 additional blocks for active engagement (predict_reveal before a counterintuitive concept, quiz after teaching, misconception for a common wrong belief), but do not balloon the count.
3. Aim for 3-7 blocks total per section (heading + 2-6 content blocks). Stop when the section's `learning_goal` is achieved.
4. End the section with a small **key_points** block summarizing 3-5 takeaways IF the section has enough material to warrant it. Skip for very short sections.

You may **reference** other sections by name ("we'll see this in 'Why TCP/IP'…", "as established in 'Layered model'…") since the full outline is shared with you, but DO NOT teach concepts that belong to other sections.

The outer pipeline will renumber `id` and `order` across sections — don't worry about global numbering."""


# These few-shot examples set the imitation bar for the block types most often
# rendered poorly by the model: interactives (4 widget_types — discriminator
# is easy to get wrong), worked_example (subgoal labeling is the whole point),
# diagram (must have real relationships), comparison (discriminative contrast),
# misconception (three-part state-refute-correct shape).
#
# Cost note: ~3-5KB added to every section call. If telemetry shows the cost
# matters, prune to the 2-3 hardest types (interactive widget_types).
EXAMPLES = """## EXAMPLES — high-quality blocks to imitate

These show the EXACT JSON shape and the level of pedagogical detail expected. Match the structure; do NOT copy the topics — write content for the student's actual topic.

### interactive (widget_type: slider_chart) — manipulation reveals a non-obvious relationship

```json
{
  "type": "interactive",
  "id": "blk_05",
  "order": 5,
  "title": "How Cache Hit Rate Drives Average Latency",
  "description": "Slide the cache hit rate. Notice how average latency drops slowly at first, then collapses dramatically — the gap between L1 and main memory is so wide that even a 95% hit rate is much slower than 99%.",
  "widget_type": "slider_chart",
  "config": {
    "widget_type": "slider_chart",
    "parameters": [
      { "name": "Cache hit rate (%)", "variable": "h", "min": 50, "max": 100, "step": 1, "default": 90 }
    ],
    "outputs": [
      { "label": "Avg latency (ns)", "expression": "h * 1 + (100 - h) * 100", "chart_type": "line" }
    ]
  }
}
```

### interactive (widget_type: toggle_comparison) — switch between TWO real approaches

```json
{
  "type": "interactive",
  "id": "blk_06",
  "order": 6,
  "title": "Hash Index vs B-tree Index",
  "description": "Toggle between the two index types. Notice which queries each can answer.",
  "widget_type": "toggle_comparison",
  "config": {
    "widget_type": "toggle_comparison",
    "option_a": {
      "label": "Hash index",
      "content": "O(1) point lookups — perfect for `WHERE id = 42`. Cannot handle range queries (`WHERE age > 30`) or `ORDER BY` because hashing destroys ordering."
    },
    "option_b": {
      "label": "B-tree index",
      "content": "O(log n) lookups — slightly slower for points but supports ranges, `ORDER BY`, and prefix matches on text. Default choice for general-purpose indexing."
    }
  }
}
```

### interactive (widget_type: input_output) — student supplies an input, sees the rule

```json
{
  "type": "interactive",
  "id": "blk_07",
  "order": 7,
  "title": "Predict the JOIN Result Size",
  "description": "Pick a join type. Left table has 5 rows; right has 3 rows; 2 keys match. How many rows does the result have?",
  "widget_type": "input_output",
  "config": {
    "widget_type": "input_output",
    "input_label": "JOIN type",
    "input_type": "select",
    "options": ["INNER", "LEFT", "RIGHT", "FULL OUTER", "CROSS"],
    "cases": [
      { "input_match": "INNER", "output": "2 rows", "explanation": "Only the rows where the join key matches in both tables." },
      { "input_match": "LEFT", "output": "5 rows", "explanation": "All left rows; non-matches get NULL on the right." },
      { "input_match": "RIGHT", "output": "3 rows", "explanation": "All right rows; non-matches get NULL on the left." },
      { "input_match": "FULL OUTER", "output": "6 rows", "explanation": "Every row from both sides; non-matches padded with NULL." },
      { "input_match": "CROSS", "output": "15 rows", "explanation": "Cartesian product: 5 × 3. No condition." }
    ]
  }
}
```

### interactive (widget_type: step_simulator) — show an algorithm one step at a time

```json
{
  "type": "interactive",
  "id": "blk_08",
  "order": 8,
  "title": "Quicksort Partition, Step by Step",
  "description": "Watch the partition step on `[3, 8, 2, 5, 1, 4, 7, 6]` with pivot `4`. Each step shows what gets compared and where it ends up.",
  "widget_type": "step_simulator",
  "config": {
    "widget_type": "step_simulator",
    "steps": [
      { "state": "[3, 8, 2, 5, 1, 4, 7, 6], pivot=4, i=-1, j=0", "description": "Initialize i (last-known-smaller pointer) to -1. j scans from the left.", "highlight": ["pivot"] },
      { "state": "j=0: 3 < 4 → i++, swap a[i] with a[j]", "description": "3 belongs on the left of the pivot. Advance i and swap (no movement here since i=j).", "highlight": ["3"] },
      { "state": "j=1: 8 ≥ 4 → skip", "description": "8 belongs on the right. Don't move it — j keeps scanning.", "highlight": ["8"] },
      { "state": "j=2: 2 < 4 → i++, swap → [3, 2, 8, 5, 1, 4, 7, 6]", "description": "2 belongs on the left. Swap it past the 8 we left behind.", "highlight": ["2", "8"] },
      { "state": "Final: pivot lands at its sorted position; left of it is < 4, right is ≥ 4", "description": "After scanning all elements, swap the pivot into place. The recursion now solves two smaller subarrays.", "highlight": ["pivot"] }
    ]
  }
}
```

### worked_example — show the THINKING, not just the answer

```json
{
  "type": "worked_example",
  "id": "blk_09",
  "order": 9,
  "title": "Identifying a Partial Dependency",
  "problem": "Table `Enrollments(student_id, course_id, student_email, course_name)` with primary key `(student_id, course_id)`. Is this in 2NF?",
  "subgoals": [
    {
      "label": "List the functional dependencies",
      "steps": [
        { "action": "Identify what determines what", "reasoning": "We want to find any non-key column that depends on only PART of the composite key — that's the definition of a partial dependency." },
        { "action": "student_id → student_email", "reasoning": "Email is a property of the student, not of the student-course pair. Knowing student_id alone tells us the email." },
        { "action": "course_id → course_name", "reasoning": "Same shape: the course name is a property of the course, not of the enrollment." }
      ]
    },
    {
      "label": "Apply the 2NF rule",
      "steps": [
        { "action": "2NF requires every non-key attribute to depend on the WHOLE key", "reasoning": "Both student_email and course_name violate this — each depends on only half of the key." },
        { "action": "Conclusion: NOT in 2NF", "reasoning": "The fix is to extract Students and Courses into their own tables, leaving Enrollments as a pure association with just the composite key." }
      ]
    }
  ],
  "takeaway": "Whenever you see a composite primary key, your first 2NF check is: does any non-key column depend on only one part of the key? If yes, that column belongs in its own table."
}
```

### diagram (flowchart) — real relationships, not a flat list

```json
{
  "type": "diagram",
  "id": "blk_10",
  "order": 10,
  "title": "TCP Three-Way Handshake",
  "diagram_type": "flowchart",
  "nodes": [
    { "id": "client", "label": "Client", "description": "Initiates the connection.", "style": "default" },
    { "id": "server", "label": "Server", "description": "Listening for incoming connections.", "style": "default" },
    { "id": "established", "label": "Established", "description": "Both sides have synchronized sequence numbers and can exchange data.", "style": "highlight" }
  ],
  "edges": [
    { "from": "client", "to": "server", "label": "SYN seq=x", "style": "solid" },
    { "from": "server", "to": "client", "label": "SYN-ACK seq=y, ack=x+1", "style": "solid" },
    { "from": "client", "to": "server", "label": "ACK ack=y+1", "style": "solid" },
    { "from": "client", "to": "established", "label": null, "style": "dashed" },
    { "from": "server", "to": "established", "label": null, "style": "dashed" }
  ]
}
```

### comparison (table) — discriminative contrast for confusable concepts

```json
{
  "type": "comparison",
  "id": "blk_11",
  "order": 11,
  "title": "Stack vs Heap Memory",
  "layout": "table",
  "columns": [
    {
      "label": "Stack",
      "color": null,
      "items": [
        { "dimension": "Allocation", "value": "Automatic — function call frames" },
        { "dimension": "Lifetime", "value": "Tied to function scope; freed on return" },
        { "dimension": "Speed", "value": "Very fast — pointer bump" },
        { "dimension": "Size", "value": "Small (a few MB by default)" },
        { "dimension": "Failure mode", "value": "Stack overflow (deep recursion)" }
      ]
    },
    {
      "label": "Heap",
      "color": null,
      "items": [
        { "dimension": "Allocation", "value": "Manual or via runtime (`malloc`, `new`, GC)" },
        { "dimension": "Lifetime", "value": "Until explicitly freed or GC reclaims it" },
        { "dimension": "Speed", "value": "Slower — bookkeeping for free lists" },
        { "dimension": "Size", "value": "Large (limited by available RAM)" },
        { "dimension": "Failure mode", "value": "Out-of-memory; leaks; fragmentation" }
      ]
    }
  ]
}
```

### misconception — state the wrong belief, refute it, give the correct one

```json
{
  "type": "misconception",
  "id": "blk_12",
  "order": 12,
  "title": "\\"Adding an index always speeds up queries\\"",
  "wrong": "If a query is slow, just add an index on the column it filters by — the database will use it and the query will get faster.",
  "why_wrong": "Indexes only help when the planner judges them cheaper than a full scan. On a small table (<1000 rows) the index lookup is often slower than scanning everything. On a query that returns most rows, the planner ignores the index because reading the index AND the table is more work than scanning once. Worse, every index slows down INSERT/UPDATE/DELETE because the index must be maintained on every write.",
  "correct": "Indexes are a tradeoff: they speed up reads on selective predicates (returning a small fraction of rows) at the cost of slower writes and disk space. Profile first with EXPLAIN. Add indexes for columns that appear in WHERE / JOIN / ORDER BY on large tables, with high-selectivity filters."
}
```
"""


def _outline_json(outline: Any) -> str:
    outline_dict = outline.model_dump(mode="json") if hasattr(outline, "model_dump") else outline
    return json.dumps(outline_dict, ensure_ascii=False, indent=2)


def build_preamble_system_prompt(language: str) -> str:
    return f"{SECTION_BASE_RULES.format(language=language)}\n\n{PREAMBLE_TASK}\n\n{BLOCK_REFERENCE}\n\n{EXAMPLES}"


def build_section_system_prompt(language: str) -> str:
    return (
        f"{SECTION_BASE_RULES.format(language=language)}\n\n{SECTION_TASK}\n\n{BLOCK_REFERENCE}\n\n{EXAMPLES}"
    )


def build_preamble_user_message(
    transcript: Sequence[Any],
    outline: Any,
) -> str:
    transcript_part = build_topic_user_message(transcript)
    return (
        f"{transcript_part}\n\n[Planned Outline]\n{_outline_json(outline)}\n\nRender the preamble blocks now."
    )


def build_section_user_message(
    transcript: Sequence[Any],
    outline: Any,
    section_index: int,
) -> str:
    transcript_part = build_topic_user_message(transcript)
    return (
        f"{transcript_part}\n\n"
        f"[Planned Outline]\n{_outline_json(outline)}\n\n"
        f"Render section index {section_index} (zero-based) only. "
        f"That is the section whose heading appears at "
        f"`sections[{section_index}]` in the outline."
    )
