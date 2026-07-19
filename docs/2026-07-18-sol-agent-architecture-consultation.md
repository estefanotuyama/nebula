My proposal is a **single conversation owner with three bounded specialists**. Not an agent swarm, not one omnipotent prompt, and not v1’s worker-per-block pipeline.

The governing rule is: **models propose; application services validate and commit**. Postgres—not any agent’s context—is authoritative for Studies, Topics, Plans, Sources, memory, and canvas state.

## 1. Agent decomposition

### TutorAgent — the sole conversation owner

One logical TutorAgent owns each Study conversation, although the Pydantic AI `Agent` instance itself should be stateless and globally reusable. Per-Study state arrives through dependencies and reconstructed history.

It owns:

- Interpreting what the learner wants.
- Asking only necessary clarification questions.
- Deciding whether to answer in chat, teach on the canvas, draft a Plan, revise existing content, or introduce practice.
- Adapting to quiz results and learner signals.
- Deciding when Topic memory should change.
- Delegating bounded artifacts to specialists.
- Giving the final conversational response after tools complete.

It does **not** own:

- Database mutation logic.
- Raw block schema authoring for substantial lessons.
- Plan structure generation.
- SVG generation.
- Source parsing or retrieval.
- History compaction.

There must never be a second agent that talks independently to the learner. Otherwise voice, learner model, and pedagogical continuity fragment.

### LessonComposerAgent — cohesive canvas authoring

This agent authors educational canvas content: prose, examples, comparisons, quizzes, flows, formulas, and the other non-Plan widgets.

It receives one bounded assignment such as:

- “Teach the intuition behind attention in 4–6 blocks.”
- “Repair the misconception exposed by quiz block X.”
- “Replace these two blocks with a clearer worked example.”
- “Continue the current lesson through objective Y.”

It owns:

- The local teaching arc.
- Block selection.
- Cross-block sequencing.
- The actual educational language.
- Source grounding for its blocks.
- Emitting validated blocks in small batches.

It has no durable conversation history and cannot modify Topic memory or Plans.

I explicitly reject one worker per block. That pattern was reasonable for batch generation, but it is poor for a live tutor:

- Every block incurs another model call.
- Sibling briefs do not produce genuine narrative coherence.
- Latency grows with block count.
- Failures become numerous and difficult to explain.
- It optimizes parallel throughput rather than the feeling of being taught.

One composer should author a short coherent segment, normally 3–8 blocks. Nebula should teach incrementally, not generate a 30-block textbook chapter after every request.

### CurriculumPlannerAgent — Plan artifact specialist

This agent produces and revises structured Plan versions. It has no canvas tools, database access, or chat history beyond the supplied planning brief.

It owns:

- Decomposing the learning goal.
- Prerequisite ordering.
- Scope boundaries.
- Item learning objectives.
- Source-to-item coverage when slides are involved.
- Preserving item identity during revisions where semantics remain unchanged.
- Suggesting whether the current Study already corresponds to a Plan item.

It returns a validated `PlanDraft`; application code persists it and updates the `plan` block.

This deserves a separate agent because a multi-session syllabus is a different optimization problem from authoring the next five teaching blocks. Combining them would inflate the Tutor prompt and encourage it to improvise shallow syllabi.

### IllustratorAgent — isolated SVG specialist

This agent receives:

- A precise visual brief.
- Nearby explanatory context.
- Theme tokens.
- Canvas width constraints.
- Appendix A’s SVG doctrine.
- A required fallback representation.

It returns an `SvgArtifact`. It cannot access the Study, chat history, or database.

Its output passes an application-owned sanitizer and validator. Failed validation is returned for correction up to two times. It runs asynchronously after a placeholder block has already reached the canvas.

The isolation is justified by a genuinely different contract: SVG is executable-ish, high-variance, expensive output with specialized layout and security validation. I would not create separate “chart,” “flow,” “analogy,” or “quiz” agents.

### Model-assisted infrastructure that is not an agent

Two narrowly scoped model calls may exist, but I would not call them agents:

- **StudyThreadCompactor:** converts evicted Study turns into a bounded structured summary.
- **SourceDigestBuilder:** creates a page-ranged overview of a large deck after deterministic parsing.

Neither has tools, autonomy, or product identity.

### Rejected alternatives

- **One giant agent:** initially simple, eventually polluted by the full doctrine, 19 widget schemas, SVG rules, Plan logic, source retrieval, and memory policy. It becomes expensive and loses instruction salience.
- **Jacques-style specialist for every content class:** legal research has strong domain/tool seams. Teaching blocks do not. The important unit is the teaching arc, not the widget type.
- **Graph-based orchestration for every turn:** unnecessary. Most turns are one Tutor run with zero or one delegation. Pydantic AI supports single-agent runs, delegation, programmatic handoff, and graphs; having those primitives is not a reason to use the most complex one. [Pydantic AI multi-agent patterns](https://pydantic.dev/docs/ai/guides/multi-agent-applications/)
- **Runtime critic/reviewer agents:** defer. Deterministic validation plus offline evals provide more value for an MVP than doubling latency with an LLM committee.

## 2. Prompt/doctrine placement

The 7,300-word doctrine should remain the **canonical policy source**, but it should not be pasted whole into every runtime prompt.

I would split it into tagged, versioned rules and compile role-specific projections. Each rule should have an identifier such as `PED-CLT-03` or `PED-RETRIEVAL-02`, allowing tests to prove that important doctrine survived compression.

### TutorAgent prompt: roughly 1,500–2,000 tokens

Contains:

- Product identity and conversational voice.
- The Study/Topic/Plan/Source invariants.
- The lesson rule.
- A 600–900-token operational teaching doctrine:
  - Diagnose before dumping content.
  - Concrete before abstract.
  - Vocabulary before dependent explanation.
  - Retrieve/predict when pedagogically useful.
  - Repair misconceptions explicitly.
  - Avoid gratuitous canvas output.
- Tool-selection policy.
- Rules for explicit confirmation and visible state mutation.

It does not contain:

- Full widget schemas.
- SVG craft rules.
- The complete syllabus planning algorithm.
- Long worked examples from the v1 doctrine.

### LessonComposerAgent prompt: roughly 6,000–8,000 static tokens

Contains the richest runtime projection:

- Approximately 4,500–6,000 tokens of teaching doctrine.
- Approximately 1,000–1,500 tokens of block-choice and sequencing guidance.
- Voice, grounding, active-engagement density, progressive disclosure, concreteness fading, and the Two-Block Rule.
- The complete 19-block decision table, but not long examples for every widget.

The discriminated block schemas add approximately another 5,000–8,000 tokens when fully exposed. That is a meaningful cost, but it is a cached static prefix and only the Composer pays it.

I would initially keep one explicit `CanvasBlockDraft` union instead of introducing deferred tool discovery. If schema size becomes a measured problem, dynamically expose only the relevant widget payloads. I would not begin with deferred schema machinery.

### CurriculumPlannerAgent prompt: roughly 3,000–4,000 tokens

Contains:

- The proven planning heuristics.
- Decomposition and prerequisite ordering.
- Core-insight identification.
- Scope discipline.
- Plan item sizing.
- Revision rules.
- Source-derived planning rules.
- Stable item identity guidance.

It should not contain prose-writing rules or SVG guidance.

### IllustratorAgent prompt: roughly 1,800–2,800 tokens

Contains:

- Appendix A in full.
- Theme-token vocabulary.
- Allowed SVG subset.
- Accessibility requirements.
- Sanitizer constraints.
- Hard size and complexity budgets.
- Required fallback behavior.

The Composer only needs a small routing rule: reference structure → `flow`; intuition/metaphor → `illustration`; quantity/change → `chart`; contrast → `comparison`.

### Compactor prompt: roughly 500–800 tokens

It extracts only:

- Questions already answered.
- Explanations or analogies the learner has seen.
- Demonstrated understanding and misconceptions.
- Open loops and promises.
- Block IDs still relevant to the dialogue.

It is explicitly forbidden from inventing Topic memory or copying full canvas content.

The full doctrine remains useful as:

- The source from which projections are compiled.
- An offline evaluator rubric.
- Documentation explaining why the runtime prompts contain their rules.

Prompt length is not pedagogy. The quality guarantee should come from traceable doctrine rules plus evals, not from repeatedly paying for 7,300 words.

## 3. Complete tool surface

The application exposes tools to agents through Pydantic AI dependencies. Tool implementations call domain services; models never receive database sessions or generic CRUD.

Toolsets should be dynamically restricted by Study state. A standalone Study should not see Topic-memory tools, and a Study without a Source should not see source-retrieval tools.

### TutorAgent tools

#### Canvas inspection and composition

- `inspect_canvas(block_ids: list[UUID]) -> list[CanvasBlockView]`

  Returns current type, revision, status, payload, source references, and immediate neighbors. Maximum ten IDs. Used when the compact canvas digest is insufficient.

- `compose_canvas(brief: TeachingBrief, placement: CanvasPlacement = Append) -> CompositionReceipt`

  Delegates to LessonComposerAgent. The brief includes objective, desired depth, constraints, optional Plan item, focus blocks, and source policy. Intermediate blocks stream to the client before the receipt returns.

- `revise_canvas(block_ids: list[UUID], instruction: str) -> CompositionReceipt`

  Loads the target blocks and delegates a revision. Existing block IDs are preserved unless the user explicitly requested removal. Changing a block from `text` to `flow` still increments the same block’s revision.

The Tutor does not receive a low-level “write arbitrary block JSON” tool.

#### Source inspection

- `search_source(query: str, source_ids: list[UUID] | null = null, limit: int = 6) -> list[SourceHit]`

  Searches only Sources available to the current Study through Study or Topic attachment. Returns bounded excerpts with page ranges.

- `read_source_pages(source_id: UUID, page_numbers: list[int], include_renders: bool = false) -> SourcePageBundle`

  Reads at most eight pages, including text, notes, asset references, and optionally rendered page images.

- `attach_source_to_topic(source_id: UUID) -> SourceAttachmentReceipt`

  Promotes a Study-attached Source to the current Topic. Requires explicit learner intent because it changes future Studies’ grounding context.

#### Plan and Topic tools

- `draft_plan(goal: str, constraints: list[str], source_ids: list[UUID] = []) -> PlanDraftReceipt`

  Calls CurriculumPlannerAgent, persists a draft version, appends or updates a `plan` block, and streams the canvas patch.

- `revise_plan(plan_id: UUID, expected_version: int, feedback: str) -> PlanDraftReceipt`

  Produces a new visible version. It never silently modifies the accepted version behind the canvas.

- `create_topic(name: str, goal: str, adopt_current_study: bool = true) -> TopicReceipt`

  Supports the valid zero-Plan Topic case. Requires explicit intent.

- `adopt_plan(plan_id: UUID, expected_version: int, topic: ExistingOrNewTopic, current_study_item_id: UUID | null = null, source_ids_to_promote: list[UUID] = []) -> AdoptionReceipt`

  Atomically creates or selects a Topic, promotes the exact Plan version, adopts the current Study, optionally maps it to a matching Plan item, and promotes selected Sources. It does not create or begin a lesson.

  The tool validator checks that the current user turn contains explicit acceptance. A model-supplied boolean is not sufficient evidence.

- `start_lesson(plan_item_id: UUID | null = null) -> LessonLaunch`

  Resolves the requested or next Plan item, creates a fresh Study linked to that item, and returns its route. It never repurposes the current Study. If called immediately after adoption, it still creates a separate context.

#### Topic memory tools

- `mark_coverage(plan_item_id: UUID, state: CoverageState, evidence: str) -> CoverageReceipt`

  Valid states are `in_progress` and `covered`; resetting coverage requires explicit learner intent. “Covered” means the planned objective was taught, not that mastery was proven.

- `remember_learner_note(kind: NoteKind, concept_key: str, observation: str, basis: EvidenceBasis) -> LearnerNoteReceipt`

  Upserts a bounded note. `basis` distinguishes an explicit learner statement from an inferred observation.

- `resolve_learner_note(note_id: UUID, reason: str) -> LearnerNoteReceipt`

  Marks a struggle or misconception resolved without deleting its evidence.

Every memory mutation emits a visible, undoable `memory.updated` UI event. It should not create chat noise, but it must not be invisible.

### LessonComposerAgent tools

- `inspect_canvas(...)`

  Same read-only semantics as the Tutor, scoped to the blocks relevant to its assignment.

- `search_source(...)` and `read_source_pages(...)`

  Available only for source-grounded composition. The Composer initially receives a prepared grounding pack and uses these tools only when it finds a gap.

- `apply_canvas_patch(operations: list[CanvasOperation]) -> CanvasPatchReceipt`

  Maximum three new or replaced blocks per call.

  `CanvasOperation` is one of:

  - `Append(blocks: list[CanvasBlockDraft])`
  - `InsertAfter(block_id: UUID, blocks: list[CanvasBlockDraft])`
  - `Replace(block_id: UUID, block: CanvasBlockDraft)`

  The service:

  - Validates each discriminated payload with Pydantic v2.
  - Validates source references.
  - Assigns IDs to new blocks.
  - Preserves IDs for replacements.
  - Commits the patch transactionally.
  - Increments block revisions and canvas version.
  - Emits the patch only after commit.

- `queue_illustration(request: IllustrationRequest) -> IllustrationReceipt`

  Creates a stable `illustration` placeholder immediately and queues IllustratorAgent. The request includes a mandatory pre-authored `flow` or `text` fallback. The Composer then continues with cheaper blocks.

The Composer terminates with structured `CompositionReport {status, addressed_objectives, block_ids, failures}` rather than free text.

### CurriculumPlannerAgent tools

None. It returns a validated `PlanDraft`. Source and Study context are prepared before the call.

### IllustratorAgent tools

None. It returns `SvgArtifact {svg, title, description, view_box, semantic_summary}`. Sanitization and retries are output validation, not model tools.

### Commands that are deliberately not agent tools

These are HTTP/application commands:

- Upload and ingest Source.
- Submit block interaction.
- Accept a Plan through a button.
- Launch a lesson through a button.
- Subscribe/reconnect to an SSE run.

Button actions should not need a model to perform deterministic state transitions. Typed conversation reaches the same domain services through Tutor tools.

## 4. Context management

The canonical transcript is stored forever. The model window is a **projection**, rebuilt for each run.

### First turn of a standalone Study

The Tutor receives:

1. Immutable Tutor system prompt.
2. Study identity and output language.
3. Source manifest, if a Source is attached.
4. Empty or restored canvas digest.
5. The user’s first message.

It receives no Topic data.

### First turn of a Study inside a Topic

The Tutor receives:

1. Immutable Tutor system prompt.
2. Topic goal.
3. Accepted Plan version:
   - Compact item outline.
   - Current assignment in full.
   - Prerequisites and neighboring items.
   - Coverage status and linked Study IDs.
4. Selected Topic learner notes.
5. Topic and Study Source manifests.
6. Current canvas digest.
7. The user message or internal `lesson_started` event.

It receives no transcript or summary from any other Study. This is a hard database and prompt-construction rule, not a prompt suggestion.

### Subsequent turns

Each request contains:

- The Tutor system prompt.
- A freshly rebuilt state envelope.
- A bounded `StudyThreadSummary`.
- Recent complete conversational turns.
- Current pinned block payload, if one is referenced.
- Current user message or interaction event.
- Only source excerpts explicitly retrieved for this turn.

It does not contain:

- Full canvas JSON.
- Full Source text by default.
- Specialist-agent transcripts.
- Historical raw tool results.
- Old Topic snapshots copied into chat history.
- Other Studies’ summaries.

### Cheap canvas perception

For ordinary canvases, inject:

`CanvasDigest {canvas_version, sections, block_descriptors, pending_jobs, failed_blocks}`

Each descriptor contains:

- Block ID.
- Type.
- Revision.
- Status.
- Heading/section association.
- A deterministic semantic label: title, question, heading text, or a short content prefix.

For up to roughly 60 blocks, all descriptors fit cheaply. Above that, older stable areas collapse to section digests such as:

- “Blocks 03–18: prerequisite explanation and worked example.”
- “Blocks 19–27: attention flow, quiz, misconception repair.”

The latest 10–12 blocks remain individually described. A pinned or explicitly mentioned block is injected in full. Anything else is fetched through `inspect_canvas`.

### History growth

Target the Tutor’s normal provider input at roughly 12,000–20,000 tokens:

- Static prompt: ~2,000.
- Active tool schemas: ~2,000–3,000.
- Dynamic Topic/canvas envelope: ~2,000–4,000.
- Study summary: maximum ~1,000.
- Recent conversation: maximum ~6,000–8,000.
- Retrieved source excerpts: up to ~4,000 when needed.

When the recent conversation crosses its budget:

1. Evict the oldest complete user/assistant turn units.
2. Update the structured `StudyThreadSummary`.
3. Keep the most recent six exchanges, subject to token budget.
4. Preserve unresolved commitments and referenced block IDs.
5. Retain raw records unchanged in Postgres.

The summary is incrementally rewritten from the previous summary plus newly evicted turns. It is not recursively generated from its own prose indefinitely; periodically it is rebuilt from selected raw turns if drift is detected.

Pydantic AI’s `ProcessHistory`/`before_model_request` hook is suitable for constructing this projection, but I would drive it from authoritative database records instead of naively slicing `message_history`. The framework explicitly supports history transformation and cautions about broken tool-call/result pairs. [Pydantic AI message history](https://pydantic.dev/docs/ai/core-concepts/message-history/)

A two-hour Study therefore remains roughly the same size after compaction. Its complete history remains resumable for the UI, while the agent sees a bounded learning-relevant projection.

## 5. Content authoring and streaming path

### Ownership

- TutorAgent authors chat.
- LessonComposerAgent authors ordinary teaching blocks.
- CurriculumPlannerAgent authors Plan structure.
- IllustratorAgent authors only sanitized SVG.
- Application services author IDs, revisions, statuses, links, and derived UI state.

### Turn path

1. The user message is committed with a unique `run_id`.
2. SSE emits `run.started`.
3. TutorAgent runs through `run_stream_events`.
4. Chat text deltas emit as `assistant.delta`.
5. If canvas work is appropriate, TutorAgent calls `compose_canvas`.
6. The Composer emits one to three blocks through `apply_canvas_patch`.
7. Each patch commits before SSE emits `canvas.patch`.
8. The client applies patches idempotently by `event_id` and `canvas_version`.
9. The Composer continues with another small batch if necessary.
10. TutorAgent receives the final composition receipt and may add a short conversational transition.
11. SSE emits `run.completed`.

Pydantic AI provides raw model and tool execution events through `run_stream_events`; application code must assemble them into the product’s stable SSE protocol. [Pydantic AI agent event streaming](https://pydantic.dev/docs/ai/core-concepts/agent/)

### What streams

- Chat streams token-by-token.
- Canvas streams **validated blocks or small block batches**, not arbitrary JSON token fragments.
- Source and illustration status transitions stream.
- Plan generation shows a `drafting` placeholder, then a complete validated Plan version.

I would not partially render malformed structured JSON for a single block. The latency gain is small compared with the complexity and visual instability. “Blocks stream as generated” should mean that block 1 appears before block 8, not that half a quiz schema appears onscreen.

### Time-to-first-content strategy

The Composer’s first patch should normally be one or two cheap blocks:

- Heading plus lead text.
- Definition plus short explanation.
- Predict-reveal plus the following setup.

Target:

- First chat token: under one second when provider latency permits.
- First validated canvas block: approximately two to four seconds.
- Subsequent batches: every few seconds.

### Expensive visuals

`flow`, `chart`, and `comparison` are ordinary structured blocks and should not require specialist calls.

For `illustration`:

1. Composer queues it with a stable block ID and fallback.
2. Canvas immediately shows a themed pending skeleton.
3. Composer continues emitting text and practice blocks.
4. IllustratorAgent runs concurrently.
5. Successful SVG replaces the placeholder under the same ID.
6. Repeated validation failure replaces it with the supplied fallback under the same ID and marks `degraded_from: illustration`.

The UI must say that the illustration could not be produced and that a structured fallback is being shown. No broken blank block and no invisible substitution.

### Failure behavior

- **Invalid ordinary block:** return validation details to Composer for up to two corrections. If still invalid, persist an error-status placeholder and return a partial composition receipt.
- **Composer fails after three blocks:** preserve the committed blocks, mark the composition partial, and let the Tutor explain that generation stopped.
- **Source evidence is insufficient:** return `grounding_insufficient`; do not fabricate a sourced block.
- **SSE disconnect:** events live in a persisted run-event log. Reconnect with `Last-Event-ID`, replay missing events, then reconcile against the canonical canvas version.
- **Provider timeout:** visible retry state, then visible failure. A lower-quality fallback model should only be enabled after it passes the same evals.
- **Concurrent interaction while composing:** one active composition per Study. A pedagogically urgent event may request cancellation after the current atomic batch; already committed blocks remain valid.
- **Process restart:** pending illustration/composition jobs are stored in Postgres. Startup either resumes safe jobs or marks them visibly interrupted. No Celery or Redis is required for the local MVP.

## 6. Memory architecture

Topic memory has two distinct shapes.

### Coverage

`CoverageRecord {plan_item_id, state, evidence_summary, evidence_study_id, evidence_turn_id, updated_at}`

Where:

- `not_started` is the default derived state.
- `in_progress` means substantial teaching has begun.
- `covered` means the item’s declared objective was addressed.
- Quiz performance does not automatically change “covered” back to “in progress”; difficulty becomes a learner note.

Write path:

- Starting a linked lesson deterministically marks the item `in_progress`.
- TutorAgent may mark it `covered` after sufficient instruction.
- Adoption of a study-first Study may initialize matching items from evidence already present on its canvas.
- User corrections can explicitly reset or remap coverage.

Coverage is naturally bounded: one current row per Plan item, with optional historical audit records excluded from injection.

### Learner notes

`LearnerNote {id, concept_key, kind, observation, basis, status, confidence, evidence_refs, last_observed_at}`

Suggested kinds:

- `prior_knowledge`
- `strength`
- `struggle`
- `misconception`
- `explanation_preference`
- `goal_constraint`

Write path:

TutorAgent calls `remember_learner_note` when:

- The learner explicitly states prior knowledge or a preference.
- A wrong answer exposes a specific misconception.
- Repeated difficulty identifies a stable struggle.
- An explanation demonstrably clicks.
- A constraint affects future teaching.

It should not store:

- Every correct click.
- Temporary mood.
- Generic praise.
- A guess unsupported by evidence.
- Facts already represented by coverage.

Read path:

At the beginning of each Topic Study, inject:

- All relevant coverage for the current and neighboring Plan items.
- Up to roughly 12 active notes, selected by:
  1. Current concept relevance.
  2. Unresolved misconception/struggle.
  3. Stable explanation preferences.
  4. Recency.
- A short count of omitted notes, allowing later inspection if needed.

This injection is the **only** cross-Study continuity mechanism.

### Bounding memory over months

- Normalize `concept_key` to a Topic-local vocabulary.
- Upsert by `(topic_id, concept_key, kind)` rather than appending duplicate notes.
- Merge evidence references into the existing note.
- Resolve or supersede stale notes instead of deleting them.
- Cap active preferences at five and injected conceptual notes at twelve.
- Keep at most roughly 100 active notes per Topic; archive least-relevant resolved notes.
- Keep raw evidence in audit storage, never in prompts.
- Build the injected digest deterministically from structured rows.

I would defer LLM-based memory consolidation. Structured upsert and deterministic ranking are safer and sufficient for one user.

## 7. Interaction events

Every event carries:

`InteractionEvent {event_id, study_id, block_id, block_revision, kind, payload, occurred_at}`

`event_id` makes submission idempotent. `block_revision` prevents an answer to an old quiz revision being applied to a replacement quiz.

| Interaction | State handling | Agent delivery | Reason |
|---|---|---|---|
| Correct multiple-choice / true-false / fill-blank | Persist attempt; reveal stored explanation | Queued for next Tutor turn | The UI already gives immediate feedback; an unsolicited “correct!” model turn adds cost and noise |
| Incorrect closed quiz | Persist attempt; reveal explanation | Immediate Tutor turn when idle; otherwise cancel composition after its current batch and enqueue as urgent | A wrong answer is a repair opportunity and may change what should be authored next |
| Open quiz | Submitted through chat | Normal user turn | Evaluation is semantic and conversational |
| Predict-reveal flip | Persist revealed state | State-only, queued for next turn | A flip does not tell the Tutor what the learner predicted |
| Plan acceptance click | Execute adoption transaction immediately | Queued informational event in the planning Study | Deterministic explicit action should not wait for a model; UI confirmation is enough |
| Typed Plan acceptance | Normal user turn; Tutor calls `adopt_plan` | Immediate within current run | Typing must reach the same domain command |
| “Start lesson” click | Create a new Study and launch Tutor there | Immediate first turn in the **new Study** | The lesson requires fresh context |
| Typed “start lesson” | Tutor calls `start_lesson`; client navigates | Immediate first turn in the new Study | Same semantic result as the button |

Queued events live in a `pending_study_signals` table and are consumed into the next state envelope. They do not become synthetic learner statements.

If a wrong quiz answer arrives while content is still being composed, the Composer checks a cancellation token between patch batches. It completes the current transaction, stops, and returns `interrupted_by_interaction`. The Tutor then reacts without corrupting canvas order.

## 8. Plan drafting and revision flow

### Initial drafting

1. Home creates a standalone Study on the first message.
2. Tutor converses normally and determines that the goal is larger than one sitting.
3. It gathers only meaningful constraints: desired outcome, current level, time pressure, and source scope.
4. Tutor calls `draft_plan`.
5. CurriculumPlannerAgent returns:

   `PlanDraft {plan_id, version, title, goal, scope, items, suggested_current_study_fit}`

   Each item contains stable key, title, learning objective, prerequisite item keys, and source page ranges where applicable.
6. Application code assigns durable item IDs, persists version 1, and appends a stable `plan` block.
7. The block first appears as `drafting`, then is replaced with the validated Plan.

The Plan block is a projection of the Plan record; it is not a second source of truth.

### Draft revision

1. Learner gives conversational feedback.
2. Tutor calls `revise_plan(plan_id, expected_version, feedback)`.
3. Planner receives the prior structured Plan, not the entire conversation.
4. Unchanged semantic items retain IDs.
5. Added items get new IDs; removed items remain in version history.
6. The same canvas `plan` block is replaced under its stable block ID.
7. The UI can highlight added, moved, and removed items.

Optimistic version checking prevents a stale Tutor run from overwriting a Plan accepted through the UI.

### Adoption

On explicit acceptance:

1. `adopt_plan` promotes the exact reviewed version.
2. It creates a Topic if necessary.
3. It adopts the current Study into the Topic.
4. Goal-first planning Studies remain unassigned to lesson items.
5. Study-first Studies may map to the suggested matching item, with visible coverage initialization.
6. Selected Sources may become Topic Sources.
7. Topic and Plan projections update.
8. A “Start first/next lesson” action appears.

Critically:

- `adopt_plan` has no `auto_start` parameter.
- It cannot invoke LessonComposerAgent.
- It cannot change the current Study’s assignment into the next item.
- Its return value is adoption metadata, not lesson content.

If the user says “accept it and start lesson one,” the second action still calls `start_lesson` and creates a new Study. Both intentions may occur in one user turn, but teaching happens in the new context.

### Revisions after adoption

- An explicit instruction such as “remove the calculus item” may create and immediately apply a new Plan version because the user authorized the exact change.
- An agent-proposed revision remains a proposal until accepted.
- Completed-item coverage is preserved when item identity survives.
- Deleting or radically changing a covered item archives its coverage and shows the consequence before applying.
- Existing Study links remain visible even if their former Plan item is retired.

## 9. Slides-source handling

### Ingestion

1. Upload creates a `Source` immediately with status `processing`.
2. Persist the original file and content hash.
3. Validate type and size.
4. Reuse the v1 parser:
   - `python-pptx` for slide text, notes, and embedded images.
   - PyMuPDF for PDF text and images.
5. Persist one `SourcePage` per slide/page.
6. Generate a manifest and searchable text index.
7. Emit `source.status` events until `ready` or `failed`.

Suggested page shape:

`SourcePage {number, title, text, notes, asset_ids, rendered_page_asset_id, token_count}`

For PPTX, I would also render complete slides through a local LibreOffice-to-PDF path where available. Extracted text and embedded images do not preserve spatial composition or charts made from PowerPoint primitives. Failure to produce renders should be visible in Source status rather than silently reducing visual understanding.

### Conversational behavior

The Tutor may acknowledge the upload immediately, but it should not claim to understand the deck until parsing completes. When the Source becomes ready:

- If the Tutor run is still active, enqueue `source_ready`.
- Otherwise show a ready state and inject the manifest on the next turn.

The learner never selects a “slides mode.” The attachment and language determine the grounding policy.

### Retrieval

For a normal single deck:

- If extracted text is below roughly 10,000–12,000 tokens, the Planner or Composer may receive it whole.
- Larger decks use Postgres full-text search plus neighboring-page expansion.
- Exact page reads remain available through tools.
- The one-time SourceDigest contains themes, vocabulary, page ranges, and detected gaps—not replacement content.

I would not add embeddings or pgvector for the MVP. Slide titles, terms, and page neighborhoods make Postgres full-text retrieval adequate for one deck. Add semantic retrieval only after an eval demonstrates misses.

### Grounding policy

Default “teach me this” behavior:

- The Source defines scope and primary claims.
- Source-derived blocks carry `source_refs`.
- The Tutor may add explanatory bridges from general knowledge, but marks them as supplemental rather than implying they came from the slides.
- If the learner asks for strict slide-only preparation, supplemental claims are forbidden.
- Sparse or contradictory slides are called out explicitly.

This is not a user-facing mode; it is a conversationally inferred source policy.

For source images, `image` blocks reference persisted asset IDs or rendered-page crops. The model never emits arbitrary local paths or external URLs.

### Plan creation from slides

CurriculumPlannerAgent receives:

- Source digest.
- Page-ranged excerpts.
- Learner goal and time constraints.
- Explicit omissions or exam emphasis.

Every Plan item includes its supporting page ranges. Subsequent lesson Studies retrieve only the relevant ranges plus prerequisite context.

Multiple-deck semester planning remains deferred.

## 10. MVP cut

If the build drags, I would simplify in this order:

1. **Defer generated SVG illustration.** Keep `flow`, source `image`, chart, and comparison. Appendix A and the placeholder/job contract remain designed, but the tool is not exposed until it passes reliability tests.
2. **Generate short lesson segments, not full lessons.** Three to six blocks per conversational move is enough to demonstrate the product and materially lowers streaming risk.
3. **Support one Source per Study or Topic.** No semester ingestion, cross-deck deduplication, OCR, or embeddings.
4. **Use deterministic memory selection only.** No memory-consolidator model.
5. **Use one strong provider/model for Tutor, Composer, and Planner initially.** A cheaper compactor is acceptable after summary evals pass.
6. **Serialize one active run per Study.** Sophisticated concurrent steering can wait; only urgent quiz repair needs cancellation-after-batch.
7. **Keep Plan revisions conversational.** Defer drag-and-drop syllabus editing and elaborate visual diffs.
8. **Do not build runtime reviewer agents.** Invest that time in a small, repeatable eval suite.

I would not cut:

- Stable block identity.
- Durable canvas patches.
- Exact Study restoration.
- Fresh Study context for every lesson.
- Visible error/degradation states.
- Topic-only cross-Study memory.
- Plan drafting and adoption.

### Riskiest component

The riskiest core component is not the Tutor prompt. It is the **structured streaming Composer coupled to a durable living canvas**.

It combines model uncertainty, block ordering, validation, transactional persistence, SSE reconnects, and interaction races. If this seam is weak, the signature experience feels glitchy regardless of teaching quality.

Mitigation:

- Prototype this seam before broad widget implementation.
- Emit only complete validated blocks.
- Cap batches at three blocks.
- Use one active composition per Study.
- Commit before emitting.
- Persist an ordered event log.
- Test disconnect/replay and cancellation.
- Run golden prompts across at least:
  - Quick explanation.
  - Multi-step procedure.
  - Misconception repair.
  - Source-grounded lesson.
  - Canvas revision.
  - Quiz interruption.
- Measure time to first chat token, first block, schema-valid rate, source-reference accuracy, and cross-block coherence.

If repeated tool-call batching proves too expensive, the fallback is one validated 3–5-block composition per conversational move—not per-block workers and not partial JSON streaming.

## The 3 decisions most likely to be gotten wrong in a system like this

### 1. Treating “agentic” as “many autonomous agents”

That fragments learner understanding and makes latency, cost, and debugging explode.

**Guard:** one Tutor owns the learner relationship. Specialists accept bounded briefs, return typed artifacts, keep no shared chat history, and cannot mutate unrelated state.

### 2. Treating raw transcript and canvas payloads as memory

That eventually drowns the model, produces stale state, and tempts cross-Study history leakage.

**Guard:** rebuild a bounded per-turn projection from Postgres; canvas is represented by digests and IDs; old Study turns compact locally; cross-Study continuity comes only from structured Topic state.

### 3. Treating streaming as a presentation trick instead of a persistence protocol

Streaming uncommitted or partially valid content leads to duplicated blocks, broken resumes, invisible fallbacks, and impossible race conditions.

**Guard:** every canvas change is a validated, transactional, versioned patch emitted after commit; SSE is replayable; block identity is stable; every degradation or partial failure remains visible.