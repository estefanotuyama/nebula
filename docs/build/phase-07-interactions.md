# Phase 7 — Interactions & block-pinned chat

**Goal:** the canvas talks back: quiz and predict-reveal interactions persist idempotently, reach the Tutor with the §3 delivery semantics (at-least-once, urgent vs queued), survive reload, and block-pinned chat works.
**Normative spec sections:** §3 "Interaction events" (table + semantics), §4.2 (`interaction_events` claiming contract), §4.6 (`POST /studies/{id}/interactions`), §5.6 (submit/ack/reveal, toasts), §2 (canvas-talks-back contract).

## Deliverables

- `POST /studies/{id}/interactions`: client `event_id` idempotency, `block_revision` guard (stale revision → typed rejection), one-closed-attempt-per-revision constraint surfaced as a domain error.
- Delivery engine per §3's table: correct closed quiz → persist + queued; **incorrect closed quiz → immediate turn when idle; if composing, cancel-after-current-batch + urgent enqueue**; open quiz answered in chat (normal turn, no interaction row consumed); predict-reveal flip → state-only, queued.
- **At-least-once claiming (§4.2 / audit I6):** a run claims signals; consumed only on run completion; claims released on failure; startup rescans unclaimed urgent events.
- Queued signals consumed into the next run's state envelope (never synthetic user messages); `interaction.recorded` events emitted; interaction projection now real in `StudyRestore` (a reloaded answered quiz stays answered — invariant 6).
- Frontend (§5.6): submit with generated `event_id` + `block_revision`; brief pending state; **reveal on server ack only**; stored-explanation reveal for closed quizzes; open-quiz answers routed into chat; predict-reveal flip persistence. Reducer handles `interaction.recorded`.
- Block-pinned chat (§2 / §5.4): click block → reference chip in composer → `pinned_block_id` on the message → pinned payload injected into that turn's projection (§3 context list).

## Out of scope

- Practice surface ([LATER]). Quiz authoring changes (Composer already has the schemas). Memory writes from interactions (phase 8 owns memory).

## Definition of done

- [ ] Pre-named tests, all green:
  - Same `event_id` re-POST → same result, one row.
  - Stale `block_revision` → typed rejection; UI contract: no reveal (renderer test).
  - Second closed attempt on the same `(block_id, revision)` rejected.
  - Urgent path: incorrect answer during composition → cancel-after-batch requested, urgent signal claimed by the next run; claim released if that run fails (crash-sim), rescanned at startup.
  - Queued signals appear in the next run's envelope and are consumed only on completion.
  - Restore: answered quiz / revealed prediction reflected at current block revisions.
  - Pinned block payload lands in the projection for exactly that turn.
- [ ] Frontend: submit→pending→ack-reveal flow tests (MSW); reducer fixture extended with `interaction.recorded`.
- [ ] Manual (driver): answer a quiz wrong mid-composition → composition stops after its batch → repair turn arrives referencing the miss.
- [ ] `make verify` green.

## Verification (phase-specific)

- Walk §3's interaction table row by row against the delivery engine.
- Confirm consume-on-completion (not on claim) — the consume-then-crash hole is the thing audit I6 closed.
- Confirm no optimistic reveal anywhere (§5.6: "optimistic is safe" was wrong).
