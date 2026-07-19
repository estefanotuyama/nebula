# Phase 4 — Frontend stream layer & minimal shell

**Goal:** the client half of the seam: one stream layer, a reducer proven against phase 3's golden fixtures, and a minimal Home + Study shell where a fake-model study visibly streams chat and starter blocks.
**Normative spec sections:** §5.1–§5.5 (shape, state management, stream layer, canvas rendering basics, the three-phase study view), §4.4 (client-side cursor/offset rules), §4.6 (routes consumed).

## Deliverables

- `src/lib/stream/` — the **only** SSE code in the app (§5.3): `StudyEventStream` (fetch-based SSE client, connects `?after={cursor}`, auto-reconnect from last applied `event_seq`, heartbeat timeout, `AbortController` cleanup), `applyEvent` pure reducer (`event_seq === cursor + 1` only; below drops; above → snapshot resync; §4.4 chat offset rules incl. `chat.sync` semantics), `useStudyStream(studyId)`.
- **Generated event types:** backend publishes the event union's JSON Schema (small backend addition: a script/endpoint exporting it); `make gen-events` emits the TS discriminated union; CI fails on drift (§5.3). `protocol_version` mismatch → snapshot-reset path.
- `StudyProvider` + reducer lifecycle per §5.2: restore initializes exactly once with its cursor; SSE events are the only writer; Query refetches never touch reducer state; `stream.reset`/gap/reducer-error → close, fresh snapshot, atomic replace, reconnect. Connection-generation token (Strict Mode double-mount safe, §5.5).
- Routes `/`, `/studies/:id` (topics route lands in phase 9). Home: centered input → `POST /studies` → navigate with bootstrap state (§4.6). Library list below (TanStack Query; simple list now, polish in phase 12).
- **Second permitted backend addition (driver ruling 2026-07-19):** `GET /library` per §4.6 — topics + standalone studies, `deleted_at` filtered, recency-ordered, minimal response schema. Fully implementable against the phase-1 schema; topics are simply empty until phase 9. Phase 9 verifies topics appear, it does not re-create the route.
- Study view with the three explicit phases `loading | chat_only | split` (§5.5): snapshot-with-blocks mounts directly in `split` with `initial={false}`; first patch after an empty snapshot triggers the transition; resizable rail persisted to `localStorage`. Basic transition now; animation polish in phase 6.
- `BlockRenderer` registry + renderers for the starter five (heading, text, callout, key_points, code) — clean but minimal; full catalog styling in phase 6.
- Reducer fixture suite consuming `tests/seam/fixtures/` (copied or path-referenced; document the mechanism): replay, double-apply, out-of-order, gap-then-resync, chat.sync-after-reconnect. MSW installed for HTTP mocking in component tests.

## Out of scope

- No interactions UI (phase 7), no topic strip (phase 9), no full block catalog (phase 6), no Framer Motion polish beyond the structural transition.

## Definition of done

- [ ] Reducer fixture suite green against the golden fixtures — unmodified.
- [ ] `make gen-events` produces types; CI drift check wired; no hand-written event types anywhere (grep).
- [ ] Manual (driver, `FAKE_MODEL=1`): Home → type → study opens chat-first → fake text streams → first patch animates to split → blocks render → reload restores exactly → kill/reconnect mid-stream recovers.
- [ ] `make verify` green.

## Verification (phase-specific)

- Grep: no `EventSource` usage; no SSE parsing outside `src/lib/stream/`.
- Read the reducer against §4.4's client rules (cursor, offsets, sync replacement scoped to `run_id`).
- Confirm restore-once + SSE-sole-writer in the provider (no setState from query callbacks).
