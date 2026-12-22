# Nebula architecture

Nebula is a conversational tutor that teaches on a persistent canvas beside the chat. This document describes the system as implemented: components, contracts, invariants and where each one lives. The code is the source of truth. When this document and the code disagree, fix one of them in the same change. Repository conventions, commands and browser QA are in [AGENTS.md](../AGENTS.md); the design system and UX contract is §12.

## Origin

The core pattern (an orchestrator agent with tools and specialist agents, driving a live canvas over SSE) comes from `jacques-api`, the backend of Jacques, a legal research agent. Estéfano Tuyama Gerassi, the author of Nebula, designed and built that backend at Argonautas before starting Nebula v2, and brought the approach here. Nebula's code, domain model and teaching design were written for Nebula.

The early v2 spec in the git history says the architecture was "stolen from `jacques-api`" and calls it "the Jacques pattern". That is the author joking about reusing his own earlier design.

## 1. System overview

```mermaid
flowchart LR
    UI[React UI] -->|HTTP command| CMD[runs/commands.py]
    CMD -->|message + run + events, one txn| DB[(Postgres)]
    CMD --> RT[RunRuntime task]
    RT --> PROJ[studies/projection.py]
    PROJ -->|reads| DB
    PROJ --> T[Tutor]
    T -->|tools| C[Composer]
    T -->|tools| P[Planner]
    C -->|queue_illustration| J[Illustration job]
    J --> I[Illustrator]
    C -->|apply_canvas_patch| PS[canvas/service.py]
    T -->|quick_block, plan projection| PS
    J -->|sanitized swap| PS
    PS -->|commit rows + run_events| DB
    PS -->|poke after commit| BUS[in-process wake channel]
    BUS --> SSE[runs/stream.py]
    DB -->|replay after cursor| SSE
    T -->|text deltas| LIVE[LiveChatHub, memory only]
    LIVE --> SSE
    SSE -->|one stream per study| UI
```

A learner turn is a **run**. The HTTP command persists the learner message, the run and its first events in one transaction, then an in-process task executes it. The run rebuilds the Tutor's context from Postgres, streams the Tutor, and every canvas change the Tutor or a specialist proposes goes through the single patch service, which commits before anything is emitted. The SSE endpoint replays durable events from Postgres and interleaves ephemeral chat deltas.

Governing rules. Everything below refines these four:

1. **One voice.** Only the Tutor speaks in chat. Specialists take typed briefs, return typed artifacts, never see the transcript and never send chat. Composer-authored canvas prose may address the learner.
2. **Models propose; services commit.** Tools call services through `deps`; agents never receive a database session.
3. **Commit before emit.** Every canvas change is validated, versioned and committed, then announced.
4. **The model window is a projection**, rebuilt from Postgres every turn, never an accumulated history.

## 2. Domain model

| Object | Tables | What it is |
| --- | --- | --- |
| Study | `studies`, `study_messages` | One conversation plus one canvas. Standalone or in a Topic; never ends; reopens to an exact restore. `canvas_version` is its optimistic-concurrency counter. |
| Topic | `topics` | A container for a goal bigger than one sitting. Has no chat of its own. Owns topic memory, its Studies and at most one accepted Plan. |
| Plan | `plans`, `plan_versions`, `plan_items`, `plan_item_coverage` | A syllabus artifact. `plan_versions` are immutable snapshots; `plan_items` carry identity only, so coverage survives revisions. Readers choose a pointer: the dashboard and lesson projection read `accepted_version`, the planning canvas reads `latest_version`. |
| Source | `sources`, `source_pages`, `source_assets` | An uploaded PDF or PPTX owned by exactly one Study or Topic. The original file is kept under `storage_key`. |
| Canvas block | `canvas_blocks`, `patch_receipts` | One row per block: stable id, `position`, `revision`, `status` (`active`, `pending`, `degraded`, `failed`), `semantic_label`, JSONB payload, `source_refs`. |
| Run | `runs` | One agent turn. `run_seq` is per-study monotonic. Stores the Pydantic AI `model_messages` (with `schema_version`) and usage. |
| Run event | `run_events` | Append-only replay log. `event_seq` is per study and allocated under the study row lock, so it is commit order. It is the SSE id. |
| Interaction | `interaction_events` | A quiz answer or predict-reveal flip. The attempt record, keyed by a client `event_id`. |
| Learner note | `learner_notes` | Memory in two scopes, `user` (global) and `topic`. |
| Illustration job | `illustration_jobs` | Async SVG work bound to one block revision. |

`users` exists without credentials. `current_user` returns the local user, and every service scopes queries by it.

Invariants that must never break:

- All conversation happens in Studies. Topics and Plans are talked about, never talked to.
- A lesson runs in its own Study. Plan acceptance and `start_lesson` never turn the current conversation into the next lesson; cross-study continuity flows only through Topic state (plan, coverage, memory).
- A Plan proposal stays a proposal until accepted. Only the accepted version reaches the dashboard and lesson context.
- [canvas/service.py](../backend/app/canvas/service.py) is the only writer of `canvas_blocks`.
- Reload restores chat, canvas, interaction state and action chips exactly, from durable state, not from events.
- No silent mutation or silent degradation. A plan draft renders as it happens, memory writes appear in the run's tool activity, and a failed drawing shows a visible fallback.
- Ownership cannot diverge. `studies`, `topics`, `sources` and `learner_notes` carry `user_id`, and composite foreign keys keep a Study's Topic, a Source's owner and a topic note under the same user.

## 3. Agents

Agents are stateless module-level Pydantic AI singletons. Per-run state (snapshot, services, run id, cancellation, wake channel, canvas run state) arrives through [`AppDeps`](../backend/app/agents/deps.py). Every invocation passes the Study id as `conversation_id`. Model roles are configured in [core/config.py](../backend/app/core/config.py). Each role is a `FallbackModel(primary, *fallback)` built in [agents/models.py](../backend/app/agents/models.py), and only the provider-neutral `thinking` setting is accepted, so settings pass unchanged to the fallback. Pydantic AI is pinned to `2.53.0`; for Luna it asks the provider to reuse the reasoning in the replayed turns (`reasoning.context: all_turns`).

| Role | Code | Default model / thinking / fallback | Receives | Returns |
| --- | --- | --- | --- | --- |
| Tutor | [agents/tutor/](../backend/app/agents/tutor/) | `openai:gpt-6-luna` / high / `google:gemini-3.8-flash` | The per-turn projection (§6) plus the learner message | Streamed chat text; all state changes through tools |
| Composer | [agents/composer/](../backend/app/agents/composer/) | `openai:gpt-6-luna` / medium / `google:gemini-3.8-flash` | `ComposeBrief` JSON + `<learner_memory>` | Canvas patches via its tools, then `composition_complete` (`ComposerCompletion`) |
| Planner | [agents/planner/](../backend/app/agents/planner/) | `openai:gpt-6-luna` / high / `google:gemini-3.8-flash` | `PlanBrief` JSON (+ grounding pages) + `<learner_memory>` | `PlanDraft`; no tools |
| Illustrator | [agents/illustrator/](../backend/app/agents/illustrator/) | `openai:gpt-6-luna` / high / `google:gemini-3.8-flash` | `IllustrationRequest` JSON (with `existing_svg` on revision) | `SvgArtifact`; no tools |
| Compactor | [agents/compactor.py](../backend/app/agents/compactor.py) | `openai:gpt-6-luna` / off / `google:gemini-3.5-flash-lite` | `CompactionInput` | `StudyThreadSummary`; no tools |

A `source_digest` role is configured but has no runtime consumer. The Composer and Planner run nested inside Tutor tools with the Tutor's `usage` and limits; the Illustrator runs later in a job; the Compactor runs after a completed run.

### Tutor tool surface

Defined in [agents/tutor/agent.py](../backend/app/agents/tutor/agent.py), argument schemas in [agents/tutor/schemas.py](../backend/app/agents/tutor/schemas.py). All tools are `strict`. A `FilteredToolset` hides `mark_coverage` and `start_lesson` without a Topic, and `read_source_pages` and `attach_source_to_topic` without a ready Source. Availability is re-evaluated per step, so tools appear mid-run after `create_topic` or `adopt_plan`.

| Tool | Contract |
| --- | --- |
| `compose_canvas(brief: NewSegmentBrief)` | Appends one teaching segment through the Composer; cannot change existing blocks. The application overwrites `audience`, `plan_item`, `plan_constraints` and `focus_blocks`, adds an opening-heading constraint when the canvas has no heading yet, and attaches grounding pages per `source_policy` (`grounding_unavailable` if pages are required but absent). Returns a `CompositionReport` computed from committed receipts (`completed`, `partial` with `incomplete_segment` / `incomplete_revision`, or `failed`), never from the model's claims. While drawings are pending, `pending_illustration_view` says what the learner sees in their place: `blank_placeholder` for a new drawing, `previous_drawing` for a revision. |
| `revise_canvas(revision: ReviseCanvasArgs)` | Rewrites 1–8 blocks in place; never appends. **Preview, then commit:** an unpinned first call returns a `CanvasRevisionPreview` (selected blocks plus neighbors on both sides, at most 10, `mutation: "none"`). A second call whose ids are a subset of that preview at the same canvas version commits through a replace-only Composer run. A pinned block may be revised directly, and only that id. The revision objective is the current learner message verbatim; `fallback_task` applies only to message-free turns; `prior_context` carries earlier facts, not edit instructions. |
| `inspect_canvas(request)` | Full payloads for at most 10 current blocks, in canvas order; unknown or foreign ids return a structured error. |
| `quick_block(block)` | Commits one block directly. Whitelist: `text`, `callout`, `formula`, `code`, `table`, `quiz`, `key_points`. At most 2 quick blocks per run, enforced by the patch service (`QuickBlockLimitError`), whose conflict message routes the rest to `compose_canvas`. |
| `remember_note` / `resolve_note` | Upsert or resolve one learner note. The Tutor sees only per-run references (`U1`, `T1`), never note ids. `(user, preference, "language")` is the reserved record of the learner's language. |
| `mark_coverage` | Topic only. `covered` means taught, not mastered. |
| `draft_plan` / `revise_plan` | Planner delegation. A `drafting` plan block is committed first, then replaced by the validated version; revisions take `expected_version` and preserve item identity. |
| `create_topic` | Zero-plan Topic; refused unless this run carries a learner message that does not refuse. |
| `adopt_plan` | Atomic adoption into a new or existing Topic, with optional mapping of the current Study to an item. `PlanService.missing_acceptance` refuses unless the learner's message in this run postdates that plan version and does not refuse it. Never starts a lesson. |
| `start_lesson` | Topic only. Resolves the next or requested item and returns a route to its own Study, idempotent through a `client_request_id` derived from run and tool call. The launched Study's first run starts as a follow-up. |
| `read_source_pages` | Up to 8 pages of a ready Source; pages read are pinned into the same turn's composition grounding. |
| `attach_source_to_topic` | Moves a Study source to its Topic on explicit intent. |

**Exact small-canvas id enums.** `revise_canvas` and `inspect_canvas` use `prepare=_prepare_canvas_block_ids`. When the digest has no collapsed section and the known ids (digest items, blocks committed or queued this run, the current preview, the pinned block) number at most `CANVAS_COLLAPSE_THRESHOLD` (60), the `block_ids` item schema becomes an enum of those exact ids, so a near-miss UUID cannot be expressed. Larger canvases keep plain UUIDs and the service rejects unknown ids.

**Composer tools** ([agents/composer/agent.py](../backend/app/agents/composer/agent.py)): `inspect_canvas()` takes no arguments and returns at most 10 blocks ending where the composition lands. `apply_canvas_patch(operations)` commits at most 3 blocks per call: append only under a compose brief, replace only within the brief's scope under a revise brief. `queue_illustration(request)` requires a pre-authored fallback block for a new drawing and may target an existing illustration under revision. The Composer's authorable union excludes `plan`, `image` and a direct `illustration`.

## 4. Canvas

The canvas is a flat ordered list of blocks. Sections are implied by `heading` blocks; there is no nesting. Schemas: [canvas/schemas.py](../backend/app/canvas/schemas.py).

| Types | Who may commit them |
| --- | --- |
| `heading`, `comparison`, `timeline`, `chart`, `flow`, `predict_reveal`, `worked_example`, `misconception`, `analogy` | Composer |
| `text`, `callout`, `key_points`, `table`, `formula`, `code`, `quiz` | Composer, or the Tutor via `quick_block` |
| `illustration` | Only the illustration job swap (`origin="job"`); the Composer queues a pending placeholder |
| `plan` | Only `origin="plan_projection"`; an authored plan block would be a forged consent surface |
| `image` | Nobody: schema and renderer exist, but no path supplies a source asset, so the service rejects it |

`chart` expressions are validated and sampled server-side into at most 100 points ([canvas/charting.py](../backend/app/canvas/charting.py)). A quiz's `correct_answer` is stored and kept in `run_events`, but stripped from every payload that leaves the server (restore and SSE).

### Patch engine

`PatchCommand { command_id, study_id, run_id?, origin, expected_canvas_version, operations[Append | InsertAfter | Replace], job_completion?, citable_pages? }`, with at most 3 affected blocks per command. `origin ∈ {composer, tutor_quick, job, plan_projection}`. `apply_patch`:

1. Validates origin rules (quick whitelist, plan/illustration/image gates).
2. Locks the study row (`SELECT … FOR UPDATE`), the single serialization point.
3. Returns the stored receipt if `command_id` is already in `patch_receipts`. Agent command ids are `uuid5(run_id, origin, tool_call_id)`, so a retried tool call cannot double-commit.
4. Rejects a run in `cancel_requested`, enforces the per-run quick-block cap, rejects a stale `expected_canvas_version` (job swaps guard the block revision and job instead) and validates every `source_ref` against the Study's pages and the composition's `citable_pages`.
5. Writes the rows, including `semantic_label`, bumps block revisions and `canvas_version`, allocates `event_seq`, stores the receipt and appends `canvas.patch` (plus `canvas.job` for a swap) in the same transaction.
6. Commits, then pokes the wake channel. Commit-before-emit is the function's shape.

`InsertAfter` exists in the service but no agent can reach it. Block order uses integer `position` with a deferrable `UNIQUE (study_id, position)`. A stale-version error updates the run's expected version in `AppDeps` and surfaces as `ModelRetry`, so the model can resend the same patch; other conflicts return a structured `tool_error`.

### Illustrations

`queue_illustration` ([canvas/service.py](../backend/app/canvas/service.py)) commits, in one canvas transaction, either a new `pending` placeholder or a revision bump that keeps the old drawing, plus an `illustration_jobs` row bound to the expected block revision. The job runner ([illustration/service.py](../backend/app/illustration/service.py)) calls the Illustrator, sanitizes the result and feeds each rejection back for up to 2 correction retries. On success it swaps in the sanitized SVG. On failure it swaps a new drawing for the Composer's fallback block (`degraded`); a revision keeps its previous drawing. A swap must match the job and the pending block at its expected revision, so a stale job cannot overwrite a newer revision.

[canvas/sanitizer.py](../backend/app/canvas/sanitizer.py) is an allowlist parser: `defusedxml`, allowlisted elements and attributes, colors only through the `ill-*` theme classes, no `style`, `href`, scripts or external references, ids namespaced per block together with their `aria-labelledby` and `url(#id)` references, the latter validated, and caps of 20,000 bytes, 400 nodes, 300 path commands and depth 16. The browser sanitizes again with DOMPurify ([lib/svg.ts](../frontend/src/lib/svg.ts)). Drawing rules live in [agents/illustrator/prompts.py](../backend/app/agents/illustrator/prompts.py) and the `VIS-*` doctrine rules, not here.

## 5. Run loop and streaming

**Lifecycle.** `runs.status`: `queued → running → completed | failed | cancelled`, with `cancel_requested` in between. `runs.trigger`: `message`, `interaction`, `lesson_start`, `work_settled`. A partial unique index allows one `running` run per study.

- `POST /studies/{id}/messages` (202) persists the message, the run and `chat.message` in one transaction. If a run is active, the new run is `queued` and the running one is set to `cancel_requested`, so a new message supersedes the in-flight turn. `client_message_id` makes retries return the same receipt.
- Runs execute as detached asyncio tasks in a lifespan-scoped registry ([runs/tasks.py](../backend/app/runs/tasks.py)). The bus and registry are in-process, and `assert_single_worker` refuses `WEB_CONCURRENCY != 1`.
- [RunLifecycle.execute_run](../backend/app/runs/lifecycle.py) claims unconsumed interactions, builds the projection and runs the Tutor with `run_stream_events` ([runs/executor.py](../backend/app/runs/executor.py)). Text fragments go to the in-memory `LiveChatHub`. Tool calls (except `inspect_canvas`) become durable `tool.activity` events. Phase changes (`awaiting`, `thinking`, `tool`, `responding`) are live `run.phase` events.
- **Cancellation is durable.** `POST /runs/{id}/cancel` sets `cancel_requested` (a queued run goes straight to `cancelled`). The in-memory token is checked between stream events, and the patch service rejects writes from a `cancel_requested` run under the study lock.
- **Finish is one transaction:** the assistant `study_messages` row and `chat.message`, the terminal status, bounded `model_messages` and usage, consumption of claimed interactions (release on failure), failure of stranded drafting plans, the study title when no committed heading has named it yet (`study.updated`; a first heading names the study in its own patch), `run.completed` or `run.failed`, and promotion of the next queued run (interaction-triggered first) with `run.started`. Follow-ups then start launched lesson runs and illustration jobs, check compaction, and start the promoted run.
- **Background work reports back** ([runs/settled_work.py](../backend/app/runs/settled_work.py)). Drawings, and files whose message was answered before they were readable, settle after the Tutor has spoken. When the last one settles and no run is active or queued, the application starts a `work_settled` run: a learner-message-free turn whose snapshot carries `settled_work` (kind, outcome, what the drawing shows, its visible labels, or what the learner sees instead). If a turn is in progress, the report starts when it completes; a learner message sent during a report cancels it and carries the news itself. Nothing records delivery: work is news to a run when it settled after the last completed run started. A failed report is not retried or shown.
- **Source-first runs:** a Study created with a file waits `queued` until ingestion reaches `ready` (promoted) or `failed` (the waiting run fails visibly).
- **Startup sweep** ([runs/recovery.py](../backend/app/runs/recovery.py)): interrupted runs become `failed` with `interrupted`, queued runs are promoted, pending jobs are re-dispatched or `interrupted`, and `parsing` sources become `failed`. Every change emits an event.
- **Interactions** (`POST /studies/{id}/interactions`): closed quiz answers are graded on the server (open quizzes are answered in chat). Attempts persist with one closed attempt per block revision and are delivered `queued`: the next run claims them, sees them as `interaction_signals`, and consumes them only when it completes.

**Streaming.** One stream per study: `GET /studies/{id}/events?after={cursor}` ([runs/stream.py](../backend/app/runs/stream.py), [runs/events.py](../backend/app/runs/events.py), `protocol_version` 2). The server subscribes to the wake channel and live chat, replays `run_events` after the cursor (`stream.reset` if the cursor is below the retention floor), sends one `chat.sync` (text, `through_offset`, phase) if a run is active, then serves wake-ups by re-reading Postgres, plus `chat.delta` fragments with per-run offsets and a `heartbeat` every `stream_heartbeat_seconds` (15). The bus carries only "this study may have new events", never payloads.

| Replayable (`id: event_seq`) | Live only |
| --- | --- |
| `run.started`, `run.completed`, `run.failed`, `tool.activity`, `chat.message`, `canvas.patch`, `canvas.job`, `interaction.recorded`, `plan.updated`, `coverage.updated`, `memory.updated`, `study.updated`, `study.compacted`, `source.status`, `source.removed`, `topic.updated` | `chat.delta`, `chat.sync`, `run.phase`, `heartbeat`, `stream.reset`, `error` |

Chat deltas are presentation, not persistence. If the process dies mid-run, the partial text is lost and the run is marked failed.

**Restore read model.** `GET /studies/{id}` returns `StudyRestore` ([studies/service.py](../backend/app/studies/service.py)), read in one `REPEATABLE READ` transaction: messages, blocks, interaction projection at current revisions, active and queued runs, `run_error` (only when the latest run failed), partial chat, tool activity, pending jobs, action chips derived from durable state, the Topic strip, source statuses and `stream_cursor`. `POST /studies` returns the same bootstrap. The client always opens the stream at `?after=stream_cursor`.

## 6. Context and memory

[studies/projection.py](../backend/app/studies/projection.py) builds each Tutor turn from Postgres:

1. The static Tutor system prompt.
2. The `model_messages` of every terminal run after `summary_through_run_seq`, spliced as whole turns so tool-call and result pairs stay intact. Failed or cancelled runs contribute only the learner's message. Stale `inspect_canvas`, `read_source_pages` and revision-preview results over 1,000 characters are truncated, and memory tool traffic is reduced to a historical marker.
3. One user-role part: `<study_context><study_snapshot>{escaped StudySnapshot JSON}</study_snapshot><learner_memory>…</learner_memory></study_context>`. The snapshot carries title, language, canvas version, current date, `thread_summary`, source manifest and grounding omissions, Topic goal with accepted plan, current assignment, neighbors and coverage, the canvas digest, this run's `interaction_signals`, `settled_work` and the `pinned_block` payload.
4. The current learner message as the native prompt (`""` for interaction turns).

**Never in the window:** full canvas JSON (the digest has id, type, revision, status, section and label; over 60 blocks, older stable regions collapse into section digests and the latest 12 stay individual), other Studies' transcripts or summaries, specialist transcripts and runs folded into the summary.

**Compaction** ([studies/compaction.py](../backend/app/studies/compaction.py)). After a completed run, the largest positive per-request `input_tokens` in that run's persisted responses is compared with `tutor_context_input_token_threshold` (200,000). At or above it, the Compactor folds every terminal run since the last summary into a `StudyThreadSummary` (answered questions, seen explanations, demonstrated understanding, misconceptions, open loops, relevant block ids) and advances `summary_through_run_seq` under the study lock with a `study.compacted` event. Missing usage logs an error and skips. The UI transcript is never touched.

**Memory** ([memory/](../backend/app/memory/)). A note has `scope` (`user` or `topic`), `concept_key`, `kind` (`struggle`, `misconception`, `clicked`, `prior_knowledge`, `goal_constraint`, `preference`), `observation`, `basis` (`stated` or `inferred`) and `status` (`active`, `resolved`, `superseded`). Upsert identity is `(scope owner, concept_key, kind)`, enforced by NULL-safe partial unique indexes. The projection injects at most 10 user notes and 12 topic notes, ranked by current-concept relevance, and a topic holds at most 100 active notes. The learner language comes from the reserved user preference note, or `undetermined`. Mutations emit `memory.updated` with an undo payload (`POST /memory/events/{id}/undo`).

## 7. Sources and grounding

Upload (`POST /studies`, multipart, or `POST /studies/{id}/sources`) stores the original file under `assets_dir`, then ingestion ([sources/ingestion.py](../backend/app/sources/ingestion.py)) parses PDF (PyMuPDF) or PPTX (python-pptx) with `source_max_bytes` (50 MiB), `source_max_pages` (300) and `source_parse_timeout_seconds` (60) into `source_pages` and `source_assets`, emitting `source.status` until `ready` or `failed`. A study's ready, non-deleted Study and Topic sources form one grounding pack in upload order, bounded by `source_grounding_token_budget` (12,000 tokens), with required pages first ([sources/grounding.py](../backend/app/sources/grounding.py)). The application, not the model, puts page text into Composer and Planner briefs. Source-derived blocks cite `source_refs`, which the patch service checks against the pages the composition was actually given. There is no full-text search or embedding retrieval, and uploaded images are not model input.

## 8. Model-facing surfaces

System prompts are single static string literals in `backend/app/agents/<role>/prompts.py` (the Compactor's in [agents/compactor.py](../backend/app/agents/compactor.py)). Tool docstrings and model-visible `Field(description=…)` text live beside their tools and schemas. Doctrine is tagged rules (`PED-*`, `VIS-*`) in [agents/doctrine/rules.py](../backend/app/agents/doctrine/rules.py), compiled into role projections in [agents/doctrine/projections.py](../backend/app/agents/doctrine/projections.py). **Put judgment in the model and guarantees in code.** A behavior that must always or never happen is enforced by a service or validator, and the prompt mentions it only so the model does not fight the wall.

### Every behavior has exactly one owner

| Surface | Owns | Never holds |
| --- | --- | --- |
| System prompt (static literal) | Role, priorities, invariants, success criteria, cross-tool routing policy, conversation contract | Per-tool mechanics, runtime data, domain knowledge the model already has |
| Tool docstrings + arg schemas | That tool's mechanics: when to use and not use, parameter semantics, side effects, invalidation warnings | Cross-tool routing, product policy |
| Tool returns | Outcome signals: receipts, ids, versions, state changes, warnings, structured errors | Policy essays, prompt repetition |
| Injected projection (dynamic) | Current application state in the user-role `<study_context>`: escaped typed JSON plus delimited learner-memory prose | Rules of any kind |
| Tutor system prompt, `<decisions>` | Reacting to `interaction_signals`, `settled_work`, `pinned_block` and `thread_summary`: when a signal or a report owns the turn, when a pin revises rather than scopes, that a summary carries no pending request | The fields' values, which the projection carries as data |
| Code | Hard guarantees: validation, caps, ownership scoping, commit-before-emit | — |
| Doctrine (`agents/doctrine/`) | Tagged teaching and visual rules compiled into role projections | Untagged prose nobody can trace |
| Evals (`backend/evals/`) | Named behaviors, coverage cases and measured failures | — |

State each rule once, in its owner. A rule exists only if it maps to a product requirement, an invariant, a known model limitation or a measured failure.

**Prompt structure.** Top-level XML sections, in this order, omitting what a role does not need: `<role>`, `<priorities>` (numbered = ranked), `<invariants>`, `<success>`, `<environment>`, `<evidence>`, `<decisions>` (observable if/then rules), `<tools>` (cross-tool routing only), `<conversation>` (language behavior; pin pt-BR explicitly), `<output>`, `<recap>`. `<recap>` restates the top priorities in at most 3 lines and appears only for the Tutor, Composer and Compactor. The Planner and Illustrator omit `<recap>` and `<tools>`, and the Compactor omits `<tools>`. Hyphen lists are equal weight; nested tags go one level deep at most. Prompts are English; teaching content follows the learner's language.

**Static first, cache aligned.** The system prompt is byte-stable across turns and contains no runtime data. Dynamic state arrives only as the escaped `<study_context>` part after history, so the cacheable prefix never changes. Examples are contrastive pairs that pin a threshold or format-exact templates; no incidental instances inside rules.

**Tool-calling contract.** Names are `verb_noun`. The docstring gives one imperative summary line, when and when not to use it, parameter semantics, what the return contains, and side effects. Schemas make invalid states unrepresentable (typed args, enums, bounds, `strict=True`), and services still validate authoritatively. Returns are typed receipts sized for the next decision, never ORM dumps or policy. Never silently substitute: a retryable model mistake raises `ModelRetry` with the correction; a state conflict returns a structured `tool_error` naming the offender. Tool exposure is restricted in code, not by prompt warnings.

**Inter-agent briefs.** Every specialist task starts from a typed Pydantic model serialized with `prompt_json` (delimiter-safe JSON, [agents/prompting.py](../backend/app/agents/prompting.py)), optionally followed by escaped `<learner_memory>`: `ComposeBrief → patches + CompositionReport`, `PlanBrief → PlanDraft`, `IllustrationRequest → SvgArtifact`, `CompactionInput → StudyThreadSummary`. Briefs are self-contained. The application supplies audience, current assignment, plan constraints, grounding pages and, for a revision, the verbatim learner request. The canvas neighborhood is not a brief field; the Composer reads it with its scoped `inspect_canvas`. A specialist cites only the pages its brief supplied. Briefs and reports are versioned (`schema_version`).

**Per-change checklist** for any prompt-bearing change:

- [ ] Sections present, tagged and in order; numbered vs hyphen semantics respected.
- [ ] Static literal first and byte-stable; dynamic context is data only.
- [ ] One owner per behavior: no tool mechanics in prompts, no policy in returns, no rules in injected context.
- [ ] Absolutes only for genuine invariants; every rule traceable.
- [ ] Examples contrastive or format-defining only.
- [ ] Docstrings and returns follow the tool contract; schemas are strict-safe; no silent substitution.
- [ ] Briefs typed, self-contained and provenance-carrying.
- [ ] [test_agent_prompts.py](../backend/tests/test_agent_prompts.py) covers the sections, ordering, tool exposure and schemas touched. Behavior quality needs an approved real-model eval, not a unit test.

## 9. Frontend

React 19, Vite, TypeScript and Tailwind v4 under `frontend/src/`.

- **Routes** ([App.tsx](../frontend/src/App.tsx)): `/` Home, `/topics/:id` Topic dashboard, `/studies/:id` Study, all inside `AppShell` + `Sidebar`.
- **Server state:** TanStack Query for library, Topic dashboard and study restore.
- **Live state:** one `StudyProvider` per open study holds a `useReducer` initialized once from a fresh `StudyRestore`. From then on SSE events are its only writer. Events that affect other surfaces invalidate the matching query keys.
- **Stream layer:** [lib/stream/](../frontend/src/lib/stream/) is the only SSE client. `StudyEventStream` is fetch-based (it always sends `?after=`), reconnects from the last applied `event_seq`, times out on a missing heartbeat and aborts cleanly. `applyEvent` in `state.ts` applies only `event_seq === cursor + 1`, drops duplicates and turns a gap, `stream.reset`, protocol mismatch or invalid event into a resync: fetch restore, replace state, reconnect. Event types in `events.generated.ts` are generated from the backend union (`make gen-events`), never hand-edited. Reducer tests use the shared fixtures in `backend/tests/seam/fixtures/`.
- **Canvas:** [features/study/canvas/BlockRenderer.tsx](../frontend/src/features/study/canvas/BlockRenderer.tsx) maps each block type to one renderer in `features/study/blocks/`, memoized on block id and revision. Interaction state comes from the interaction projection, not the payload. Libraries: KaTeX, Shiki, `@xyflow/react` + dagre, Recharts, DOMPurify, Framer Motion.

## 10. Persistence

Postgres 16, SQLAlchemy 2 async, Alembic in `backend/alembic/versions/` with a single head; never edit a committed migration. Conventions: UUID keys, `timestamptz`, `text`, enums as `text` + `CHECK`, and JSONB only for data that is rendered but never queried (block payloads, plan snapshots, model messages). User-facing deletes are soft (`deleted_at` on topics, studies, sources); `runs`, `run_events` and `interaction_events` are never user-deleted.

Constraints and indexes worth knowing:

| Rule or query | Mechanism |
| --- | --- |
| One running run per study | partial unique `runs(study_id) WHERE status = 'running'` |
| Commit-ordered replay | unique `run_events(study_id, event_seq)`; unique `runs(study_id, run_seq)` |
| Stable block order under insert | `UNIQUE (study_id, position) DEFERRABLE INITIALLY DEFERRED` |
| One accepted Plan per Topic | partial unique `plans(topic_id) WHERE status = 'accepted'` |
| Memory upsert identity | partial uniques per scope + `CHECK ((scope = 'user') = (topic_id IS NULL))` |
| One closed attempt per block revision | partial unique `interaction_events(block_id, block_revision)` |
| A Source has one owner | `CHECK (num_nonnulls(study_id, topic_id) = 1)` |
| Study-creation idempotency | partial unique `studies(client_request_id)`; `lesson_launch_receipts`, `patch_receipts` |
| Library and dashboard recency | partial `studies(user_id | topic_id, last_activity_at DESC) WHERE deleted_at IS NULL` |
| Projection hot paths | `runs(study_id, run_seq DESC)`; partial `interaction_events(study_id) WHERE consumed_at IS NULL`; partial active user notes |

Queries use explicit read models with bounded counts; lazy loads and per-row queries are forbidden. `runs.model_messages` and `study_messages` both store the transcript deliberately: one is the framework log for the projection, the other the UI transcript.

## 11. Observability, configuration and tradeoffs

**Logfire** ([core/logfire.py](../backend/app/core/logfire.py)) instruments FastAPI (no headers, bodies or request attributes), HTTPX (no headers or bodies) and Pydantic AI (format v5, no request parameters or binary content). Prompt and completion content is exported only with `LOGFIRE_PYDANTIC_AI_INCLUDE_CONTENT`, SQL spans only with `LOGFIRE_SQLALCHEMY_ENABLED`, and export only with `LOGFIRE_TOKEN`. Application logs carry `safe_exception_attributes` (type and frames), not raw messages. Lifecycle spans with `study_id`, `run_id` and `role`: run execution, source ingestion, illustration job, compaction and startup recovery. The first committed canvas block per run logs its latency.

**Configuration** is `pydantic-settings` in [core/config.py](../backend/app/core/config.py), overridable through `backend/.env` with `__` nesting (for example `TUTOR__MODEL`); keep `.env.example` in sync. The quick-block cap and other product rules are code constants, not settings. `FAKE_MODEL=1` swaps in scripted `FunctionModel` agents ([runs/executor.py](../backend/app/runs/executor.py)) for offline UI work and tests.

**Local-first tradeoffs, on purpose:** one worker process, in-process task registry and wake channel, Postgres as the only moving part, local disk assets served at `/assets`, no authentication. Scaling out means replacing the wake channel and task registry with cross-process equivalents and adding auth; the service-layer ownership scoping is already in place.

## 12. Design system and UX

The frontend's visual and interaction contract, as implemented. Tokens live in [styles/globals.css](../frontend/src/styles/globals.css), the only CSS file, and are the only source of colour, radius, shadow and easing. [styles/tokens.test.ts](../frontend/src/styles/tokens.test.ts) enforces the contrast, focus and cursor contracts below. Change token values, not names.

**Stance.** Restrained chrome in the manner of Linear: monochrome, hairlines, dense quiet lists, icons over text buttons, at most one filled primary per view. Serif is the editorial voice; sans is all chrome. An element must support learning, orientation, agency or trust. When in doubt, choose the quieter option. Desktop is the target, a normal tablet width must not break, and a mobile redesign is out of scope.

### Color

- One dark theme. Surfaces step `--bg-deep` (code wells, scrims) → `--bg-elev` (the chrome ground) → `--bg` (the inset sheet) → `--surface` (cards) → `--surface-2` (raised, hover) → `--surface-3` (tracks, disabled fills). Elevation comes from these steps. Shadows are for true overlays only (overlay sidebar, plan flyout, Jump to latest, the selection pill, the resync notice) plus the composer's `--shadow-composer` lift.
- Text is `--fg` with the alpha ramp `--fg-secondary`, `--fg-muted`, `--fg-faint`, `--fg-ghost`. Edges `--edge-faint`, `--edge`, `--edge-strong` are white at low alpha.
- **Chrome is monochrome.** `--nebula-accent` (Tailwind `brand`) is ink, equal to `--fg`, and `--color-ring` follows it. Interactive chrome rests at `fg-muted` or `fg-secondary`, turns `fg` on hover, and gains emphasis through a surface step or the ink primary, never through hue.
- Hue appears in two places only: canvas content, through the study accent ramps (`study-mint`, `-apricot`, `-periwinkle`, `-lilac`, `-rose`, `-gold`, `-cyan`, each with `-soft` and `-line`), and the semantic states `correct`, `warning` and `info` (`info` is content-level only, never chrome).
- **A semantic state belongs to the system, never to the lesson.** `warning` means the software did something the learner did not ask for, or an answer was wrong: a failed or degraded block, a failed run, an error line, a wrong quiz answer. Material that teaches a trap is content and takes `study-rose` (the callout's "Watch out" variant, misconceptions, an analogy's "Where it breaks"). A deleted study is an outcome, so its page is `fg-muted`, not `warning`.
- Borders: `edge-faint` for dividers and the sheet ring, `edge` for interactive boundaries (the composer, secondary buttons). A card is drawn by its fill, not a border.
- **The edge ramp draws boundaries, never marks.** Anything that carries meaning (an SVG stroke or fill, a selected-option dot, a plan status glyph) is painted from the fg ramp.

### Typography

- `--font-ui` (system sans) for all chrome: sidebar, buttons, chat, labels, captions. `--font-editorial` is Fraunces 400 and 500, bundled through `@fontsource/fraunces` with no external font request, and appears only at editorial moments: page titles, the sidebar wordmark, canvas headings and block titles, the plan flyout's topic name. `--font-mono` for code.
- Two weights, 400 and 500. Body and UI 14px, captions 12–13px `fg-muted`, section labels 11px uppercase `tracking-[0.14em]` in chrome and on the canvas alike.
- A page title is one treatment: serif, `tracking-tight`, 30–40px (Home 32/40, Topic 32/34, the study error pages 30). The scale lives in Tailwind sizes. `globals.css` declares no type ramp, and tokens.test.ts fails on an unused `--t-*`, `--ls-*` or `--lh-*` token.
- Canvas tiers come from [blocks/typography.tsx](../frontend/src/features/study/blocks/typography.tsx), never a per-renderer class string. Document headings (`heading` blocks only) are serif `text-4xl`/`3xl`/`2xl` by level. `BLOCK_EYEBROW` is a fixed word naming the block kind, `brand` on the canvas. `BLOCK_TITLE` is serif `text-xl` and names this block, figure or prose alike. `BLOCK_SUBTITLE` names a part inside a block. Table headers and emphasized prose stay outside the tiers.
- Prose measure is 45–75 characters: the canvas spine is `max-w-2xl` and prose-first blocks cap text at `75ch` inside it.
- `font-variant-ligatures: none` on `code`, `kbd`, `pre`, `samp` and `.mono`, so code shows characters a learner can retype.

### Layout

- **Ground and sheet.** Chrome (sidebar, chat rail, study top bar) sits on one `bg-elev` ground with no dividers between its regions. Content (Home, Topic, the study canvas) is an inset sheet: `bg-bg`, an 8px gutter, `rounded-sheet` (`--r-sheet`, 14px) and a 1px `ring-edge-faint`, which is the only chrome/content boundary.
- **App frame** ([AppShell.tsx](../frontend/src/components/AppShell.tsx)). A 240px sidebar is docked on Home and Topic; collapsing hides it and persists in `localStorage` `nebula.sidebar.collapsed`. The study route never docks it: its top-bar toggle opens it as an overlay.
- **Study** ([StudyShell.tsx](../frontend/src/features/study/StudyShell.tsx)). A 48px top bar (breadcrumb, Citations toggle when blocks cite a Source, coverage pill only when `plan_item_count > 0`), then the chat rail on the left, the splitter, and the canvas sheet on the right. The split layout renders from the first paint, empty canvas included.
- **Splitter.** The 8px gutter is an ARIA window splitter: a focusable `role="separator"` with `aria-orientation="vertical"`, `aria-valuenow`/`min`/`max` in whole percent (25–50) and `aria-valuetext`. Left/Right nudge 1%, Home/End jump to the ends, and pointer drag resizes. The width persists in `nebula.study.rail-width` (default 35%). The rail keeps a `min(21.25rem, 50%)` floor so the composer never clips, and a grab mark appears only on hover, focus or drag.
- **Canvas.** The pane pads `py-8 pl-10 pr-6` (the left padding is the action gutter). Every block fills one centered `max-w-2xl` document spine, so all blocks share a left and a right edge; tables wider than it scroll inside their own frame. The one exception is a flow diagram, which may break out up to the pane (`canvas-visual-breakout`, sized by `cqw`) because without the width it falls back to a list. Nothing is drawn beside the spine except the action gutter. [Canvas.tsx](../frontend/src/features/study/canvas/Canvas.tsx) sets vertical rhythm from the block above: 12px under a `heading`, 48px above a `heading`, 24px otherwise. Multi-column blocks choose columns from the width they receive and stack before prose becomes a ribbon; a horizontal timeline of three or more steps is a list.
- **Pictures never enlarge.** An illustration sits in a full-width frame, with its width capped at its SVG viewBox width, an `image` is `max-w-full`, and the flow frame is the size `planFlow` computed. The flow diagram disables zoom and pan and hands the wheel back to the page.

### Components

- **Buttons** ([ui/button.tsx](../frontend/src/components/ui/button.tsx)). The primary is a full ink pill (`bg-fg text-bg-deep`, h-8, weight 500): hover `bg-brand-strong`, pressed `bg-fg-secondary`, a 150ms colour transition. Disabled takes `surface-3`/`fg-faint` in chrome and `opacity-60` on the canvas. Secondary is a hairline `border-edge` pill with `text-fg-secondary`. Ghost and icon buttons have no border and no box: `text-fg-muted`, hover `bg-surface-2 text-fg`, 28px targets with 16px `lucide-react` icons. Destructive actions are ghost with `text-warning`, never a filled red button. Text buttons such as "Delete" or "×" do not appear in chrome; icon-only controls carry an `aria-label`.
- **Radius.** Full pill for text buttons and send/stop, `rounded-md` (8px) for icon buttons and inputs, `rounded-xl` (12px) for cards, `rounded-sheet` (14px) for the sheet and user bubbles, `rounded-2xl` for the rail composer, 18px for the Home composer.
- **Composer** ([Composer.tsx](../frontend/src/components/Composer.tsx)) is shared by Home and the rail: one bordered surface with chips, an auto-growing textarea (Enter sends, Shift+Enter breaks a line), a ghost attach button and a 30px ink send pill. Stop replaces send while a run is live. Errors are one `text-warning` `role="alert"` line below it.
- **Block cards** ([blocks/containers.ts](../frontend/src/features/study/blocks/containers.ts)). `BLOCK_CARD` is `rounded-xl bg-surface px-5 py-4` with no border. A hairline appears only where the fill is at or below the canvas step (code on `bg-deep`, the flow frame on `bg-elev`) or where the border marks something to act on or its result (quiz, quiz verdict). A callout-like block, misconception included, keeps its eyebrow, title and body inside one neutral card. Secondary emphasis inside a card uses spacing and type, not a nested card.
- **Per-block actions** live in the left gutter as ghost icon buttons. On hover-capable pointers the gutter action is hidden until focus is visible inside the block or the block is pinned; coarse pointers always see it. Pointer users ask by selecting text, which raises the "Ask about this" pill ([SelectionAsk.tsx](../frontend/src/features/study/canvas/SelectionAsk.tsx)). The block itself is never a click target. Library row actions follow the same `contextual-row` rule, revealed by row hover or focus.
- **References.** A message about a block quotes it above the text (`MessageReference`: a quiz's full question, otherwise the block's label); activating the quote scrolls to the block and washes it. An open quiz offers Answer in the chat until a message is about it, then Continue in the chat.
- **Copy.** Sentence case, verb-first buttons, no terminal punctuation on labels, no "please" or exclamation marks. An error says what happened and what to do in one sentence.

### Accessibility contracts

- **Focus** is one rule in the `globals.css` base layer: `:focus-visible { outline: 1px solid var(--color-ring) }`. A filled ink button offsets it by 2px so it lands on the dark surround, and the canvas scroll region draws it inset. The composer replaces the textarea outline with a flush `fg-faint` border. `outline-none` is allowed only when a visible replacement is in the same rule. Never use `edge-strong` for focus: it falls below 3:1.
- **Enforced by tokens.test.ts:** `--fg-faint` clears 4.5:1 on every surface step (it carries 11–12px text); `--fg-faint` and `--fg-muted` clear 3:1 as non-text marks on every surface; opaque `ill-fill-*` classes clear 3:1 on the panel; no `fill`/`stroke` resolves to an edge token in CSS or in `.tsx` utilities; the focus rule sets a 1px solid ring; enabled buttons get `cursor: pointer`; ligatures stay off in code; no unused type tokens.
- **Keyboard.** Library row actions and canvas gutter pins are reached with Left/Right from their row or from the canvas pane, not as sequential Tab stops. The study route's first stop is Skip to canvas; the docked sidebar is preceded by Skip to content.
- **Overlays** (overlay sidebar, plan flyout) use [lib/useModalFocus.ts](../frontend/src/lib/useModalFocus.ts): a `bg-bg-deep/70` scrim, `role="dialog"` with `aria-modal` and a name, focus moved in and trapped, focus restored to a still-connected opener, and Esc closes it.
- **Non-visual readings.** A chart renders its points as an `sr-only` table and a multi-series chart shows a visible key. Jump to latest sits in a permanently mounted `aria-live="polite"` region. A failed run header and system failure notices carry `role="alert"`, and the study loading shell carries an `sr-only` `role="status"`.

### Illustration theming

Model SVG may colour only through the `ill-*` classes, which the server sanitizer allowlists and `globals.css` maps to tokens: `ill-text`, `ill-text-muted`, `ill-text-on-fill` (near-black, for labels on an accent fill), `ill-panel`, `ill-fill-a`/`-a-soft` (ink), `ill-fill-b`/`-b-soft` (apricot), `ill-stroke`, `ill-stroke-a`, `ill-stroke-b`. Strokes carry a 1px `bg-deep` drop-shadow edge so they stay legible across bright fills. Renaming or adding a class requires the same change in [canvas/sanitizer.py](../backend/app/canvas/sanitizer.py) and the Illustrator prompt.

### Motion

Motion makes a state change legible and never carries information on its own. **No animation gates visibility:** every entrance ends on the element's resting state with `animation-fill-mode: backwards`, so a hidden tab or a skipped frame still reads correctly.

- **Easings** (`--motion-*`, exposed as Tailwind `ease-*`): `enter` (ease out) for arrivals, `exit` (ease in, shorter) for departures, `emph` for morphs, fills and height growth, `spring` for confirmations, `glide` for the canvas follow and the illustration frame. `--motion-morph` is 620ms. framer-motion code mirrors `enter` and `exit` as numeric arrays in AppShell and TopicStrip.
- **Keyframe classes** in `globals.css`: `motion-rise` (520ms, first chips and greeting words), `motion-arrive` (360ms, 8px, a new canvas block, staggered 140ms within a batch), `motion-lift` (the optimistic user bubble), `motion-roll-in`, `motion-slide-in` (moves without fading, for text that must read from its first frame), `motion-pop-in`, `motion-jump-in` (Jump to latest, selection pill), `motion-shake` and `motion-ping` (live quiz verdicts, coverage), `motion-draw` (a finished illustration fades in inside its frame), `motion-highlight` (a new Recents row), `motion-fill` (the Topic progress bar), `motion-grow` (the run trace opening) and `motion-revise` (a 1.4s wash behind a block the tutor rewrote).
- **Route morphs.** `navigate()` in [lib/navigation.ts](../frontend/src/lib/navigation.ts) and `App`'s popstate handler wrap route changes in `document.startViewTransition`. Persistent elements share `view-transition-name`s: `sheet`, `composer`, `sidebar`, `first-message` (Home field ↔ first user bubble) and `study-title` (Topic row ↔ breadcrumb). The departing picture fades out above the arriving one within 140ms, so texts never dissolve through each other; the first message travels at the bubble's own size. A study not yet cached gets up to 350ms to load first. There is no morph without View Transitions support, under reduced motion, or in a hidden document.
- **Arrivals.** Canvas blocks rise only on their first appearance after load; blocks present at load render at rest; revisions get the wash but not the rise. A pending illustration already shows its title and holds its frame; when the drawing lands, the same frame eases to its height (`illustration-frame`, 360ms) and the blocks below move with it. Canvas blocks carry no layout animation, which would slide text over its neighbours. Framer `layout="position"` glides Recents rows when they reorder. Overlays slide in on `enter` and leave faster on `exit`. Restored quiz verdicts render at rest.
- **The Nebula mark** ([NebulaMark.tsx](../frontend/src/components/NebulaMark.tsx)) is twelve dots around a core in `currentColor`, with an eight-dot cut at 24px and below. It is the run's motion: `still`, `thinking` (per-dot breathing), `tool` (a swell travels the ring), `composing` (the ring draws inward). One-shots are `assemble` (a live run header appears), `settle` (a turn finishes live), `burst` (a topic's last item is covered live, once per topic), `boot` (Home, first visit of the day) and `greet` (the pointer reaches the Home composer). Live labels use `.shimmer-text`, which stays readable at every frame.
- **Reduced motion** is one switch: a global `prefers-reduced-motion` rule collapses every CSS animation and transition to an instant change, freezes the mark and turns shimmer into plain `fg-muted`; `MotionConfig reducedMotion="user"` covers framer-motion; route morphs are skipped.

### Experience invariants

- **No silent degradation.** A failed block says "This block could not be produced." A degraded illustration shows its structured fallback or previous drawing under a `warning` notice. Streamed text appears plainly, without animation or half-typed markup. A run shows one status line that names its current step, never its duration; the step list opens only on request. The line has settled before the answer starts, and an answer without steps takes its place, so a turn never shifts. A failed run keeps its trace expanded, marks the failing step and never auto-collapses. The page never blanks: errors are one quiet line near the failed thing, with a normal retry control.
- **An action never flips back.** A request settles before the stream or the next page shows its result, so a control keeps its busy or done look until that result is on screen. Only a failure offers it again.
- **Loading is structure, not text.** Skeletons are `bg-surface-2` pulses at full resting opacity. The study route's loading shell is the split frame it is about to fill.
- **Empty states are one-line invitations.** Canvas: "Your tutor is preparing the lesson…" with the composing mark while a run is live, "This lesson is covered, but the canvas is empty." for a covered item, "Send a message to begin. The canvas fills as the lesson unfolds." before the first message, and the second sentence alone after it. Rail: "Your conversation with the tutor appears here." with composer autofocus, or "Questions about this lesson appear here." when the canvas already has blocks. The coverage pill never reads "0 of 0 covered".
- **Arrival never moves a reader.** Chat and canvas follow new content only when the reader is already at the bottom ([lib/useFollowLatest.ts](../frontend/src/lib/useFollowLatest.ts)), gliding on `--motion-glide` in 320 to 600ms by distance (instant under reduced motion; a pane reflow and Jump to latest stay instant because background tabs can suspend frames). The chat is grouped into turns, and the last one is at least a pane tall: a sent message rises to the top and its answer grows down into the room below. An answer that outgrows the room is announced by Jump to latest, not followed; what the tutor adds on its own is followed from the bottom. The canvas is read from the start: what one run appends lands with its first block 32px from the top, then grows downward without moving the reader or announcing itself. Sending a message returns the chat to its live end, and the canvas goes to what that run appends unless the learner scrolls it meanwhile. A `work_settled` run neither moves the canvas nor holds the composer. A glide in flight still counts as at the bottom, so a burst of appends keeps following, and a reader who scrolls mid-glide takes over. A drawing that lands above the last block moves nothing the reader is following. Otherwise Jump to latest appears. A quiz answered in view holds the next canvas append behind Jump to latest so the verdict stays on screen.
- **Quizzes select, then confirm.** Options form a radio group, a secondary Check button commits the one attempt, and the line "You get one attempt. The answer follows either way." is its description. The answered state shows the correct answer and the learner's answer. The answer key arrives only in the interaction projection, never in the block payload.
- **Grounding is legible, never a confidence score.** The Citations lens gives every block one provenance line: its source page, "Made by the tutor to explain", or "From the tutor’s own knowledge".
- **Deletion confirms inline.** Trash arms an in-row confirm/cancel pair and makes no request. No modal and no undo toast appear, and focus moves to New study after deletion.

## 13. Where to change what

For block types, SSE events, routes, settings, agent behavior and queries, follow **Placement** in [AGENTS.md](../AGENTS.md). Entry points:

| To change | Start at |
| --- | --- |
| Tutor behavior or tools | [agents/tutor/prompts.py](../backend/app/agents/tutor/prompts.py), [agents/tutor/agent.py](../backend/app/agents/tutor/agent.py) |
| Lesson authoring | [agents/composer/](../backend/app/agents/composer/), [agents/doctrine/](../backend/app/agents/doctrine/) |
| Canvas validation or commit rules | [canvas/service.py](../backend/app/canvas/service.py), [canvas/schemas.py](../backend/app/canvas/schemas.py) |
| SVG safety | [canvas/sanitizer.py](../backend/app/canvas/sanitizer.py), [lib/svg.ts](../frontend/src/lib/svg.ts) |
| What the Tutor sees each turn | [studies/projection.py](../backend/app/studies/projection.py) |
| Run lifecycle, queueing, cancellation | [runs/commands.py](../backend/app/runs/commands.py), [runs/lifecycle.py](../backend/app/runs/lifecycle.py) |
| Stream protocol | [runs/events.py](../backend/app/runs/events.py), [runs/stream.py](../backend/app/runs/stream.py), [lib/stream/](../frontend/src/lib/stream/) |
| Reload behavior | [studies/service.py](../backend/app/studies/service.py) (`StudyRestore`) |
| Plans, adoption, lessons | [plans/service.py](../backend/app/plans/service.py) |
| Model roster | [core/config.py](../backend/app/core/config.py), [agents/models.py](../backend/app/agents/models.py) |
| Block rendering | [features/study/blocks/](../frontend/src/features/study/blocks/), [BlockRenderer.tsx](../frontend/src/features/study/canvas/BlockRenderer.tsx) |
| Tokens, focus, motion | [styles/globals.css](../frontend/src/styles/globals.css), [styles/tokens.test.ts](../frontend/src/styles/tokens.test.ts) |

Contract tests: [tests/seam/](../backend/tests/seam/) (stream, replay, lifecycle), [test_patch_engine.py](../backend/tests/test_patch_engine.py), [test_revise_path.py](../backend/tests/test_revise_path.py), [test_svg_sanitizer.py](../backend/tests/test_svg_sanitizer.py), [test_agent_prompts.py](../backend/tests/test_agent_prompts.py).
