# Phase 5 — The seam, live (minimal Tutor + Composer)

**Goal:** replace the fake executor with real agents: a minimal Tutor orchestrating a real Composer whose validated patches stream through the phase 2–4 pipeline. The riskiest seam (§3) runs green end to end. **Seam green here unlocks EXP-1.**
**Normative spec sections:** §4.5 (the run-loop mapping, all of it), §3 (governing rules, Tutor/Composer rows of the cast table, `compose_canvas`/`apply_canvas_patch` contracts), §6.1 (per-role config, FallbackModel edges, the ⚑ risk register — the Gemini check lives here).
**Also normative:** `docs/PROMPTING.md` — every system prompt, tool docstring, tool return, and inter-agent message in this phase follows it; the driver verifies against its checklist.

## Deliverables

- `agents/deps.py` (or equivalent): the per-run deps dataclass — study snapshot, service handles, `run_id`, cancellation token, event emitter — delivered via **pydantic-ai's first-class DI** (`RunContext[AppDeps]`); tools reach services only through deps (CLAUDE.md convention).
- `agents/tutor/`: module-level stateless `Agent`; **minimal** prompt (persona + §1 invariants + the lesson rule + block routing one-liner — the full doctrine projection is phase 8's job); tools this phase: `compose_canvas`, `quick_block` (wired to the phase 2 origin rules).
- `agents/composer/`: starter-set block schemas; `apply_canvas_patch` tool (≤3 ops per §3) calling `canvas/service.apply_patch`; a first compact block-choice guidance prompt (full doctrine projection in phase 8).
- Run loop per §4.5: Tutor via `run_stream_events`/`event_stream_handler` (text still streams around tool calls); `compose_canvas` = nested `composer.run(..., usage=ctx.usage, usage_limits=...)`; Composer receives the **application** event emitter through deps; `CompositionReport` computed **from committed patch receipts, never model claims**; `model_messages` + usage persisted on the run.
- Projection builder v0 (`studies/projection.py`): system prompt + spliced recent `model_messages` as whole turn units + user message. (Full injection contract: phase 8.)
- Per-role config live: Tutor/Composer on `openai:gpt-5.6-luna` per §6.1, `FallbackModel` wired with unified `ModelSettings.thinking` only (§6.1 sharp edges).
- Logfire spans carrying `study_id`/`run_id`/`role` (§6.4) via `logfire.instrument_pydantic_ai()`.
- Tests (FunctionModel-scripted): delegation, patch streaming, cancellation, report honesty (below).

## Out of scope

- Full tool surface, memory, digest, injection contract (phase 8). Full block catalog (phase 6). Planner/Illustrator (phases 9/10). No prompt-quality iteration beyond "works honestly" — prompt craft is not this phase's DoD.

## Definition of done

- [ ] Pre-named tests (FunctionModel; no real providers), all green:
  - A teaching intent → Tutor calls `compose_canvas`; scripted Composer emits 2 patches → blocks committed, `canvas.patch` events ordered, report block_ids match receipts.
  - `CompositionReport` reflects committed receipts even when the scripted model claims otherwise.
  - Quick-block cap: scripted third `quick_block` in one turn → tool error surfaced to the model, no third block.
  - Cancellation mid-composition: first batch lands, second rejected at the lock, run ends `cancelled`, canvas consistent.
  - Nested usage propagates to the parent run's persisted usage.
- [ ] Autonomous smoke (`FAKE_MODEL=1`, zero real calls): scripted teaching turn → segment streams in ≤3-block patches → reload mid-composition → exact restore + replay.
- [ ] The real-provider seam smoke and the §6.1 Composer-vs-Gemini fallback check are **deferred to Checkpoint A (BUILD_PLAN) — human present, real keys, not part of this phase's DoD.**
- [ ] `make verify` green.

## Verification (phase-specific)

- Read the run loop against §4.5 line by line (event_stream_handler, deps-carried emitter, receipts-not-claims, whole-turn splicing).
- Confirm agents are module-level singletons; per-run state only in deps.
- Confirm no agent code holds a DB session (§3 governing rule 2 — services only).

## Post-phase milestone

**Checkpoint A** (BUILD_PLAN): the real-provider seam smoke + Gemini fallback check, with Estéfano. Only then EXP-1 (spec §6.1): config-swap Tutor+Composer to `deepseek-v4-pro`, study for a week, decide by Layer-1 measurements + feel. Real use, not a build phase — later phases proceed meanwhile.
