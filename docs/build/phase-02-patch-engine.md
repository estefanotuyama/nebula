# Phase 2 — Patch engine & event log core

**Goal:** §4.3 implemented exactly: an idempotent, conditional, transactional PatchCommand pipeline where `canvas/service.py` is the only writer of `canvas_blocks` and commit-before-emit is the function's shape.
**Normative spec sections:** §4.3 (the whole section), §4.2 (canvas_blocks, run_events, patch_receipts semantics), §2 (block contract for the starter set), §3 tool surface (origin rules: quick-block whitelist + ≤2/turn cap).

## Deliverables

- `canvas/schemas.py`: block discriminated union (Pydantic v2) for the **starter set only**: `heading`, `text`, `callout`, `key_points`, `code`. Payload validation is real (e.g. callout kinds, code language). Union designed for extension (phase 6 adds the rest).
- `canvas/service.py`: `apply_patch(command)` per §4.3's four steps — validation (payloads, source refs, origin rules incl. the quick-block whitelist and per-`run_id` ≤2 cap), study row lock as the single serialization point, `command_id` receipt lookup, `expected_canvas_version` / `expected_revision` rejection, one short transaction (ids, revisions, `canvas_version`, `semantic_label`, receipt, `canvas.patch` event row with its `event_seq`), commit, then wake-channel poke.
- Deterministic `semantic_label` computation (§4.2: title / question / heading / content prefix).
- `event_seq` + `canvas_version` allocation under the study row lock (§4.4: per-study commit order).
- A minimal wake-channel interface (`core/`): "study S may have new durable events" — payload-free by contract (§4.4). Real bus lands in phase 3; here it's the seam the service pokes, testable with a recording fake.
- Cancellation check at the lock per §4.3 (durable `cancel_requested`; the runs table exists from phase 1).
- Tests `backend/tests/test_patch_engine.py`.

## Out of scope

- No SSE endpoint, no run loop, no agents (phases 3/5). No block types beyond the starter five. No illustration/job origins beyond accepting the `origin` enum shape.

## Definition of done

- [ ] Pre-named tests, all green:
  - Idempotency: re-applying the same `command_id` returns the stored receipt; no double rows, no second event.
  - Stale `expected_canvas_version` rejected; stale `expected_revision` on Replace/InsertAfter rejected.
  - Append assigns contiguous positions + semantic labels; InsertAfter shifts later rows in-transaction (deferrable constraint holds).
  - Replace bumps revision, preserves id.
  - Commit-before-emit: the wake poke happens only after commit (recording fake asserts ordering); on validation failure, no event row and no poke.
  - Quick-block origin: non-whitelisted type rejected; third quick block for the same `run_id` rejected.
  - Concurrency: two concurrent `apply_patch` calls serialize — `event_seq` strictly contiguous, no lost update.
  - Every committed patch payload is recoverable from `run_events` (the audit-trail-for-free property).
- [ ] `make verify` green.

## Verification (phase-specific)

- Read `apply_patch` against §4.3's numbered steps — same order, same lock, receipt check under the lock.
- Confirm no other module writes `canvas_blocks` (grep).
- Confirm the ≤2 cap and whitelist live in the validator, not in any prompt-adjacent code (§3: structural, not prompted).
