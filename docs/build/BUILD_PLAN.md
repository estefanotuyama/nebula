# Nebula v2 — Build Plan

**This file is the build's state tracker and driver protocol.** Any session — human or agent, before or after a context compaction — resumes the build by reading this file first. `NEBULA_V2_SPEC.md` is the constitution; the work orders (`phase-*.md`) point into it and never restate its contracts. On any conflict: the spec wins, and the conflict gets reported, never improvised around.

## The driver loop (one phase per invocation)

Run via `/phase` (`.claude/commands/phase.md`), or manually:

1. Read this file. The next phase = the first row not `done`. If a row is `implementing`/`verifying`, resume it where its notes say.
2. Launch the implementer: `codex exec` with the preamble below + the phase's work order. Record the session id in the phase table.
3. Verify — four standard checks plus the work order's phase-specific checklist:
   - **DoD fresh:** re-run every definition-of-done command yourself.
   - **Diff traceability:** every changed file maps to the deliverables list; zero out-of-scope edits.
   - **Test honesty:** read the tests — they must assert the real contract (the pre-named tests in the work order), not be shaped to pass.
   - **Standards:** comment slop, CLAUDE.md truth, `.env.example` currency — all review-blocking (see CLAUDE.md).
4. Findings go back into the **same codex session**: `codex exec -m <model> -c model_reasoning_effort=xhigh --sandbox workspace-write resume <session-id> "<findings>"`. **Always pin the model flags — `resume` does NOT inherit the session's model** (it silently falls back to the user's codex config default; verified 2026-07-19). Flags go on `exec`, before `resume`. After ~2 failed fix rounds, or if the session is visibly confused, abandon it: fold the findings into the work order and start a fresh session (escalate the model per the policy below).
5. Green → the driver commits (`type: summary` conventional commits, files split logically, no Co-Authored-By), pushes, waits for CI green.
6. Update this file: status, commit hash(es), session id, deviations. Stop — one phase per invocation.

## Implementer policy

- Default: `codex exec` with `gpt-5.6-terra`, reasoning effort `xhigh`.
- **Sol phases — 2, 3, 5** run on `gpt-5.6-sol` xhigh (protocol-subtle: the patch engine, the streaming protocol, the live seam).
- Escalation: a phase Terra cannot land in two fix rounds re-runs on Sol xhigh with the findings folded in.
- The implementer never commits. The driver commits after verification passes.
- **Codex quota exhausted 2026-07-19 mid-phase-9 (resets Jul 25) → implementer switched to Claude Opus agents** (user-directed fallback), same protocol: driver launches with the same preamble + work order, agent never commits, findings return to the same agent session. Opus agents run locally (not sandboxed), so they CAN run the DB suite themselves — the driver still re-runs every DoD command independently.

## Codex preamble (prepend verbatim to every phase launch)

> You are implementing one phase of Nebula v2. Read, in order: `CLAUDE.md`, your work order (path given below), and the spec sections the work order lists in `NEBULA_V2_SPEC.md`. The work order's section list scopes what you *implement*, not what you may *read* — the whole spec is always available, and semantics referenced by your sections (enum values, catalogs, contracts) may live elsewhere in it. Rules: the spec is normative — if the work order or the existing code contradicts it, or anything is ambiguous, STOP and report the conflict; do not improvise around it. Touch only files covered by the deliverables list. Follow CLAUDE.md's conventions, documentation standard, and testing standard exactly. Run the definition-of-done commands yourself before reporting. Tests must never call a real LLM provider (`ALLOW_MODEL_REQUESTS = False` is set in conftest and must stay). Do NOT commit. End your run with: what you built, any deviations, and the DoD command output.

## Phase table

| # | Phase | Model | Status | Session | Commit(s) | Notes |
|---|-------|-------|--------|---------|-----------|-------|
| – | Pre-0: driver setup (checklist below) | driver | done | – | 7ea4017, 58f0fba, 15323c1 | v1 branch + v1-final tag at 2e94ffc |
| 0 | Scaffold & repo mechanics | terra | **done** | 019f783b-b618-73d2-8563-054f57a5f985 | 7eac5de, 5ecd167, b9c536d, acd7222 | 3 fix rounds, CI green 2026-07-19. Sandbox had no network/Docker: driver ran uv sync / npm install / Postgres / DoD itself — expect the same every phase. Placeholder `.env` lives at `backend/.env` (config reads it relative to `backend/`). |
| 1 | Schema, migrations & constraint suite | terra | **done** | 019f7862-acc2-72c0-9559-4b05c938d0a8 | 3902c7e | 2 fix rounds (FK-cycle use_alter; expired-instance access after rollback). §4.2 integrity + index walk verified against live pg_constraint/pg_indexes. 30/30 tests on real Postgres. |
| 2 | Patch engine & event log core | **sol** | **done** | 019f7880-7317-74c1-afb0-499a1a6a00ee | 7316df7 | zero fix rounds. 40/40 on real Postgres; §4.3 step walk, single-writer grep, structural cap/whitelist all verified. |
| 3 | Streaming protocol & run infrastructure | **sol** | **done** | 019f78ad-05a3-7e83-a59f-bd68b5849781 | 0d3360e, 62f1740, 624ae74, c2833d1 | 1 fix round (UOW flush-ordering FK bug; Row.tuple deprecation). 60/60 on real Postgres, CI green. §4.4 connect sequence / crash matrix / payload-free bus / event_seq-as-SSE-id all verified. |
| 4 | Frontend stream layer & minimal shell | terra | **done** | 019f78dc-3d4d-71b0-96ca-7a983fa98756 | 4bf6baa, ad484cd, 701d970 | 1 stop (GET /library ruling) + 4 single-shot fix rounds (datetime wire format; RTL ambiguity; dead v1 CSS imports; Vite proxy vs HTML navigation — the last two found only by the manual browser smoke). Full smoke passed incl. mid-stream reload recovery. CI green. |
| 5 | The seam, live (minimal Tutor + Composer) | **sol** | **done** | 019f78fd-704d-72b1-a581-5972cf05d36c | 2cf1ad2, 23b7dcf, 05df680, 5e24fec | **zero fix rounds — 71/71 first try.** §4.5 walk, PROMPTING.md checklist, receipts-not-claims (vs a scripted lying composer), browser smoke all verified. Fake mode now runs the REAL executor via FunctionModel bindings. **Seam green → Checkpoint A + EXP-1 await Estéfano.** |
| 6 | Full block catalog & renderers | terra | **done** | 019f7929-2cef-74b3-8c46-e9f25b63053d | 7c0cd47, 0853dbd, 7c63b73, 64e070b, e1bf14c | 19/19 types verified vs §2; AST allowlist read (floats-only eval, no bignum path); 2 correct stops (illustration states = phase 10). 7 findings-rounds, all browser-QA-driven: motion pkg name, ResizeObserver stub, seed script, **h-dvh fixed frame** (canvas taller than viewport scrolled the whole app), xyflow CSS via module import, **SVG presentation attrs reject CSS var()** → Tailwind token classes, numeric-axis tick cap. Ruling: the design system is dark-only (single :root token set, v1 canonical) — the work order's light-theme check is vacuous. CI green. |
| 7 | Interactions & block-pinned chat | terra | **done** | 019f7969-0bf7-71e3-b1e7-ebb0478a1026 | (3 commits ending 48c260d) | **zero fix rounds — 124/124 + 17/17 first driver run.** §3 delivery table walked row-by-row; I6 claim contract verified (claim at context build under lock, consume only on completed, release on fail/interrupt, startup urgent rescan); no optimistic reveal (state derives solely from server projection). Manual urgent-path smoke verified live in browser + DB. CI green. |
| 8 | Tutor completion: tools, projection, memory | terra | **done** | 019f7986-2ac1-7520-8a81-fb0077943ecb | (5 commits ending 48b84d6) | 1 fix round (MissingGreenlet in memory service — expired server-default timestamps after flush). 132/132 + 18/18. §3 injection contract verified cell-by-cell (both study kinds); digest query provably payload-free; FilteredToolset in code. **Measured prompt sizes vs §3 budgets: Tutor 1,732 tok (budget ~1.5–2k), operational tier 614 (600–900), Composer 6,004 (6–8k static), teaching tier 4,727 (4.5–6k) — all inside.** Autonomous memory smoke: note → toast+Undo → injected into a fresh standalone study's projection. CI green. |
| 9 | Planner, Plans, Topics & adoption | terra→**opus** | **done** | codex 019f79b0-0d21-79b3-a0b0-6f9693afcc82 → opus agent a7918ceb4e5c03626 | (4 commits ending d101b40) | 1 correct stop (client_request_id ruling). **Codex quota died in round 1 → Opus agent finished** (4 rounds: stale tuple-contract tests; StudyShell split rework — resting layout must never depend on rAF, Motion dropped from the shell; unreachable rail default; Vite proxy prefix map). 141/141 + 23/23. Full §1 deep-goal flow verified live: draft → accept → topic dashboard → Continue → fresh lesson Study with assignment + coverage in_progress. Deferred to phase 13: Canvas block-entrance tweens freeze under suspended rAF (same class). CI green. |
| 10 | Illustrator & illustration jobs | **opus** | **done** | opus agent | (6 commits ending CI-green) | 1 fix round (eager provider construction at import — CI-only failure, placeholder .env masked it locally). Sanitizer hand-read as adversary: true allowlist, clean-AST re-serialization, forward-ref id validation, all caps — passed. §4.3 job-origin guard + DOMPurify defense-in-depth verified. Illustrator prompt 1,192 tok (under the ~1.8–2.8k budget — accepted). 174/174 + 26/26. **Checkpoint B now unlocked (real GLM-5.2 render + memory/plan feel-checks) — awaits Estéfano.** |
| 11 | Sources: parser, ingestion, grounding | **opus** | **done** | opus agent | (4 commits ending 59ab367) | zero fix rounds. Parser diffed vs v1 — true port (typing-compat + page-cap only). Promotion race-safe (study lock, one txn). Live smoke: pptx upload → queued run → ready(3 pages) → promoted → grounded blocks w/ valid source_refs + unmarked supplemental callout, chip live. Greps clean (no FTS/embeddings). 193/193 + 27/27, no-env CI repro green. CI green. |
| 12 | Compactor, library polish & soft delete | **opus** | **done** | opus agent | (5 commits ending be04e4b) | zero fix rounds. Trigger measures the post-summary projection tail; compactor has no tools/product identity, prompt 789 tok; threshold in .env.example. Live smoke: threshold 300 → 4 compactions → thread_summary + summary_through_run_seq=4 in DB, reloaded UI transcript COMPLETE (invariant 6). Titles decision recorded: deterministic-only, no retitle tool in §3. 207/207 + 29/29, no-env repro green. CI green. |
| 13 | Hardening, latency, dev ergonomics, README | **opus** | implementing | opus agent | | launched 2026-07-19 |

## Pre-phase-0 driver checklist (no codex involved)

**Fresh-session warning:** until this checklist runs, the repo-root `CLAUDE.md` is **v1's and stale** — ignore it; this file and the spec govern. The checklist replaces it.

- [x] In the nebula repo: `git branch v1 && git tag v1-final` — v1 preserved; master becomes v2 land. *(both at 2e94ffc)*
- [x] Install `docs/build/CLAUDE_V2.md` as the repo-root `CLAUDE.md` (replacing v1's) and create root `AGENTS.md` containing exactly: `All agent instructions live in CLAUDE.md — read it before doing anything.`
- [x] Commit the definition package (spec §7, docs/build/, .claude/commands/, CLAUDE.md, AGENTS.md).

**Inputs only Estéfano can supply:**

- [x] `.env` with **placeholder** provider keys — the app must boot with them; the build makes **zero real LLM calls**. Real keys appear only at the human-present checkpoints below. *(verified 2026-07-18: all four provider keys are placeholders, LOGFIRE_TOKEN empty)*
- [x] The v1 teaching doctrine (~7.3k words) — phase 8's projection source. If it exists as a document, drop it at `docs/teaching-doctrine-v1.md`; otherwise the driver mines the `v1` branch and stops only if it's genuinely too thin. *(no doc; verified `backend/app/generation/prompts.py` on `v1` is ~7.3k words — mining at phase 8 is viable)*

## Real-provider checkpoints (human present — the only place real keys and real spend exist)

The build itself is provider-free: `ALLOW_MODEL_REQUESTS = False` in tests, `FAKE_MODEL=1` for every autonomous smoke. Everything that needs a real model call is batched here and run by Estéfano + driver together (each checkpoint is a handful of study turns — cents):

- **Checkpoint A — after phase 5 (gates EXP-1):** the real seam smoke ("explain X" → streamed composition, mid-composition reload/replay, TTFT sanity) and the §6.1 Composer-vs-Gemini fallback check. Keys: OpenAI + Google.
- **Checkpoint B — after phase 10:** memory persisting across studies (phase 8), the deep-goal plan flow (phase 9), a real GLM-5.2 illustration + forced-failure degrade (phase 10). Keys add: DeepSeek, Z.ai.
- **Checkpoint C — after phase 13:** the latency harness run for real numbers (§4.8 targets), a real slides study with whatever deck Estéfano picks that day (phase 11), a long-study compaction feel-check (phase 12). Then the stop-condition review.

Checkpoint items are **not** part of any phase's DoD — phases close on their provider-free DoD; checkpoints get checked off here when run.

## Milestones between phases

- **After phase 5 (seam green): EXP-1 unlocks** — config-swap to `deepseek-v4-pro` (Tutor thinking off, Composer strict) and a week of real studying, per spec §6.1. Real use, not a build phase; later phases proceed in parallel.
- **After phase 13:** stop-condition review against spec §7.4.

## Deviations log

*(newest first — every improvisation, spec conflict, or scope change lands here with a date)*

- 2026-07-19 (phase 9): implementer stopped correctly — §4.6 requires idempotency keys on mutating commands, but `POST /topics/{id}/studies` creates a run-less Study (zero-plan Topic) with nowhere to persist one. Ruling: `studies.client_request_id` (nullable UUID, partial unique index WHERE NOT NULL) added via migration 0002; it is THE idempotency mechanism for all study-creating commands (`POST /topics/{id}/lessons` uses it too, rather than overloading the lesson run's `client_message_id`). Spec §4.2 gains the column; migration 0001 stays untouched (one head, never edit after commit).
- 2026-07-19 (phase 5): Tutor/Composer settings dicts unified from `{"effort": ...}` to `{"thinking": ...}` (`False`/`"low"`). The §6.1 table's "effort" wording describes model behavior; the implementation rule is line 547's "cross-provider chains use only the unified `ModelSettings.thinking`" — the phase-0 shape was the latent violation. Enforced structurally (`_unified_settings` raises on provider-specific keys). Planner/Illustrator/Compactor settings still hold provider-specific keys in config — **phases 9/10/12 must unify them when wiring those roles.**
- 2026-07-19 (phase 4): implementer stopped correctly on a work-order sequencing gap — phase 4's Home requires the library list but `GET /library` was owned by phase 9. Ruling: `GET /library` moves into phase 4 as a second permitted backend addition (it's fully implementable against the phase-1 schema; topics list is empty until phase 9). Phase 9 now verifies rather than creates it. Both work orders amended.

- 2026-07-19 (phase 3): **UOW flush-ordering pitfall** — our models define no `relationship()` (phase-1 design), and SQLAlchemy derives cross-mapper INSERT ordering from relationships, not bare FK columns; a single flush containing parent+child objects of different mappers can emit the child first (FK violation). Rule: every multi-mapper write enforces dependency order with explicit `await session.flush()` between levels. Include this pitfall in every future launch prompt alongside the expired-instance one.

- 2026-07-19 (standards, user-directed): **`docs/PROMPTING.md` created and made normative** for phases 5/8/9/10/12 (work orders updated; CLAUDE.md conventions line added). It defines the system-prompt structure (XML sections, numbered=ranked/hyphen=equal lists, reasoning-off recap rule), the one-owner-per-behavior surface table, the tool-calling contract (docstrings as prompt surface, ModelRetry vs structured conflicts, strict-schema collisions), and the inter-agent message contract (typed self-contained briefs, provenance, versioning). Sources: OpenAI + Google prompting guides, the practice-validated jacques playbook, Estéfano's structure preferences (XML tags; colleague's list-semantics convention).
- 2026-07-19 (phase 1): implementer blocked on schema gaps (correct) plus a misreading — it treated the work order's "normative spec sections" as a *reading* fence and wouldn't take enum values from §2/§3; the preamble now says the list scopes implementation, not reading. Driver rulings: canonical enum sets written into §4.2 conventions (block types = §2 catalog; sources uploaded|parsing|ready|failed; coverage not_started|in_progress|covered; note kinds + `preference`; note status active|resolved|superseded). ON DELETE for the named gaps: `sources.study_id`/`topic_id` CASCADE (the single-owner CHECK makes SET NULL unsatisfiable); `plans.canvas_block_id` SET NULL; `interaction_events.study_id`/`block_id` CASCADE, `claimed_by_run_id` SET NULL; `run_events.run_id` SET NULL (the replay log outlives run pruning); `study_messages.run_id`/`pinned_block_id` SET NULL; `illustration_jobs.*` CASCADE; `studies.topic_id` SET NULL (a purged topic leaves standalone studies); `user_id` roots RESTRICT. current_user = get-or-create the single `users` row at startup, no fixed UUID.
- 2026-07-19 (phase 0, round 3): CI caught what local verify didn't — `make verify` lacked frontend tsc. Fixed: `make frontend-typecheck` added to verify (verify must stay a superset of CI); `vitest.config.ts` split from `vite.config.ts` (Vite 6/Vitest 2 type conflict). Also: `logfire[pydantic-ai]` extra doesn't exist in logfire 4.37 — pyproject uses `logfire[fastapi,httpx,sqlalchemy]`; pydantic-ai instrumentation is in the base SDK.
- 2026-07-19 (phase 0, verification): the spec §6.1 table wrote two fallback ids bare (`gpt-5.4-nano`, `gemini-3.1-flash-lite`), violating its own "explicit model ids only" rule — a bare Gemini id would infer the wrong provider in pydantic-ai. Driver ruling, written into the spec: `openai:gpt-5.4-nano`, `google:gemini-3.1-flash-lite`.
- 2026-07-19 (phase 0): implementer stopped on two §6.1 ambiguities (correct behavior). Driver rulings, written into the spec table: Tutor effort defaults to `none` (`low` env-overridable — the row's own TTFT rationale decides it); Illustrator explicit model string is `zai:glm-5.2` (pydantic-ai 2.13.x has a dedicated Z.AI class per the market scan; Z.ai direct ids are lowercase).
- 2026-07-18 (pre-0): `.gitignore` ignored `.claude` wholesale, blocking the checklist's requirement to commit `.claude/commands/`; changed to `.claude/*` + `!.claude/commands/`. No other setup deviations.
