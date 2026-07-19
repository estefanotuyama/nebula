# Phase 3 — Streaming protocol & run infrastructure

**Goal:** §4.4's protocol closed end to end against a fake run executor: SSE with per-study commit-ordered replay, the run lifecycle with queued turns and durable cancellation, StudyRestore, the startup sweep — and the seam test suite that proves it.
**Normative spec sections:** §4.4 (whole), §4.5 (task registry / lifecycle / single-worker paragraphs — not the agent mapping), §4.6 (create study, send message, restore, events, cancel routes), §4.8 (seam suite + golden fixtures + fake-model mode).

## Deliverables

- `runs/`: run lifecycle service (statuses per §4.2; `run_seq` under the study lock; one *executing* run enforced; **202 + queued turn** on message-while-running with promotion when the current run ends; `client_message_id` idempotency; durable `cancel_requested` + cancel-after-batch semantics defined at the patch-engine lock).
- In-process study event bus (`core/`): wake channel only — "study S may have new durable events", never payloads (§4.4).
- `GET /studies/{id}/events?after=` — fetch-SSE-compatible endpoint implementing the §4.4 connect sequence: subscribe → replay `> after` → high-water mark → serve wakeups from the DB past the mark. Heartbeat, `stream.reset` when the cursor is below retention, `protocol_version` envelope, §4.4 error payload shape.
- Chat delta/sync mechanics: per-run monotonic offsets, the reconnect **sync barrier** (durable replay → `chat.sync {through_offset}` → buffered live deltas), assistant message + terminal run status + `chat.message`/`run.completed` in one transaction.
- `GET /studies/{id}` → the `StudyRestore` read model in one `REPEATABLE READ` snapshot per §4.6 (messages, blocks, interaction projection — empty but shaped, active/queued run + partial-chat metadata, pending jobs, action chips from durable state, source statuses, `stream_cursor`).
- `POST /studies` (multipart per §4.6, Source path stubbed to reject uploads until phase 11 — explicit 400, not silent) returning bootstrap `StudyRestore` + cursor; `POST /studies/{id}/messages`; `POST /runs/{id}/cancel`.
- **Fake run executor** behind the same interface the real agent loop will use (phase 5): scripted assistant text (streamed as deltas) + a scripted starter-set canvas patch. Env-selectable (`FAKE_MODEL=1`) — this is §4.8's fake-model mode, born here.
- Task registry per §4.5: lifespan-scoped, strong refs + exception callbacks, single-worker enforcement, shutdown grace, startup sweep (`running` → failed-interrupted visibly; stuck states recovered).
- `tests/seam/` + **golden stream fixtures** (recorded JSON event sequences) written to `tests/seam/fixtures/` for phase 4's frontend suite.

## Out of scope

- No pydantic-ai agents (phase 5). No interactions endpoint (phase 7). No topics/plans routes. No frontend.

## Definition of done

- [ ] Pre-named seam tests, all green:
  - Reconnect at cursor N replays exactly N+1… — no duplicate, no gap, across multiple runs' events.
  - Snapshot→stream handoff: events committed between snapshot and subscribe are neither missed nor duplicated (drive with controlled interleaving).
  - Sync barrier: durable events → one `chat.sync` → only then live deltas; offsets contiguous.
  - Message during an executing run → 202, persisted queued turn, promoted in order when the run completes; `client_message_id` retry returns the same result.
  - Cancellation: durable flag; patch acquiring the lock pre-cancel finishes, post-cancel is rejected; run ends visibly `cancelled`.
  - Crash-window heal: commit-then-no-wake is recovered by reconnect replay (simulate a dropped poke).
  - Restart sweep: a `running` run at boot becomes failed-interrupted and emits visibly.
  - Terminal-transaction atomicity: assistant message, run status, and `chat.message` land together or not at all.
- [ ] Golden fixtures generated deterministically (stable ids via seeded factories) and committed.
- [ ] `make verify` green.

## Verification (phase-specific)

- Walk §4.4's crash matrix row by row — point at the test or mechanism covering each stage.
- Confirm the bus never carries payloads (grep event publish sites).
- Confirm `event_seq` is the SSE id and the only ordering the client will ever see.
