# Phase 9 — Planner, Plans, Topics & adoption

**Goal:** the deep-goal flows work end to end: plan drafting live on canvas, revision with stable identity, the atomic adoption transaction, fresh-Study lessons, coverage, and the Topic surface.
**Normative spec sections:** §3 (Planner row, plan tools, "Plan flow", the lesson rule, adoption contract), §1 (object model, canonical flows, three surfaces), §4.2 (plans/plan_versions/plan_items/coverage), §4.6 (accept/lessons/topic routes), §5.5–5.6 (topic strip, plan block UI, action chips).
**Also normative:** `docs/PROMPTING.md` — every system prompt, tool docstring, tool return, and inter-agent message in this phase follows it; the driver verifies against its checklist.

## Deliverables

- `agents/planner/`: no-tools `Agent` returning validated `PlanDraft` (stable item keys, objectives, prerequisites, page ranges); prompt seeded from v1's planning heuristics; model per §6.1 (`deepseek:deepseek-v4-pro`, thinking max, Gemini fallback).
- `plans/` service: version persistence (immutable snapshots, §4.2), `latest_version`/`accepted_version` reader split (proposals stay proposals — audit C6), plan block projection via patch origin `plan_projection` (`drafting` → validated swap, same block id), optimistic `expected_version`.
- Tutor tools: `draft_plan`, `revise_plan` (identity-preserving), `create_topic`, `adopt_plan` (atomic per §3: topic create/select, exact-version promotion, current-Study adoption, optional item mapping + coverage init, source promotion; **no auto_start; validator requires explicit user acceptance in the current turn**), `start_lesson` (always a fresh Study; returns route).
- Routes: `POST /plans/{id}/accept` (deterministic, idempotent re-POST), `POST /topics/{id}/lessons` (idempotent via `client_request_id`), `POST /topics/{id}/studies`, `GET /topics/{id}` (accepted snapshot + coverage + studies), `GET /library` (topics + standalone studies) — **the route already exists (phase 4 driver ruling); this phase verifies topics appear in it, extending the response only if the phase-4 shape lacks a §4.6 field.**
- Coverage: deterministic `in_progress` on linked lesson start; `mark_coverage` with evidence; quiz failures → notes, never coverage resets (§3).
- Injection contract topic branch completed (goal, plan snapshot + full current assignment, neighbors, coverage, topic notes) — closing phase 8's conditional.
- Frontend: `/topics/:id` dashboard (§1: plan outline with statuses, "Continue: next item", studies list, + New study), topic strip + slide-over (§5.5), interactive plan block with Accept button + simple what-changed list (§5.6), action chips derived from durable restore state, `topic.updated`/`plan.updated`/`coverage.updated` reducer + query invalidation.

## Out of scope

- Multi-deck topic sources ([LATER]). Polished plan diff highlighting ([LATER]). Practice surface ([LATER]).

## Definition of done

- [ ] Pre-named tests, all green:
  - Adoption atomicity: one transaction creates/selects the Topic, promotes the exact version, adopts the Study, maps the item, promotes sources — or nothing (fault injection mid-transaction).
  - Acceptance validation: `adopt_plan` without current-turn user acceptance evidence → rejected (a model-supplied boolean is not evidence).
  - `start_lesson` never reuses the current Study; new Study carries `plan_item_id`; lesson injection contains the full current assignment.
  - Revision: unchanged items keep ids; coverage survives; stale `expected_version` rejected; dashboard/injection read accepted only while the planning canvas shows latest.
  - One accepted plan per topic enforced end to end; re-POST of accept returns the receipt.
  - Zero-plan Topic valid (`create_topic` + `POST /topics/{id}/studies`).
- [ ] Frontend: topic dashboard + strip render tests; accept-button flow (MSW); chips-from-restore test (chip survives reload).
- [ ] Autonomous (`FAKE_MODEL=1`, scripted Planner): the §1 deep-goal flow — plan drafts on canvas → accept → topic exists, study adopted → "Start first lesson" → fresh Study opens knowing its assignment. The real-provider run is deferred to Checkpoint B (BUILD_PLAN).
- [ ] `make verify` green.

## Verification (phase-specific)

- The lesson rule, structurally: grep confirms no path from adoption to Composer invocation; `start_lesson` cannot return the current study.
- Proposals-stay-proposals: dashboard queries pin to `accepted_version`.
- Walk §1's canonical flows against the implementation, all five.
