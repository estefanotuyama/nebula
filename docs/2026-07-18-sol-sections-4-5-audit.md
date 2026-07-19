# Audit verdict

I would not start the full build from sections 4–5 unchanged. The broad architecture is strong, but the streaming seam is not yet a closed protocol: it lacks an atomic snapshot cursor, a per-study commit-ordered sequence, safe `chat.sync` ordering, and server-side patch idempotency. Those are correctness defects, not implementation details.

The other major blocker is Plan versioning: immutable snapshots and mutable `plan_items` currently disagree about which revision is authoritative. The frontend also cannot satisfy “exact restore” because several visible states exist only in events or `interaction_events`, not in the restore payload.

I audited the event log, patch engine, SSE module, and reducer as one seam rather than four independent modules. That is where most of the high-severity findings come from.

## 1. Findings, severity-ranked

### Critical

#### C1. The snapshot → stream handoff can lose events

The restore route returns transcript, blocks, and topic strip, but no replay cursor; the frontend then hydrates once and connects SSE afterward ([§4.6](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:409), [§5.2](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:448)).

Concrete failure:

1. `GET /studies/S` reads canvas version 7.
2. The Composer commits event 42 and canvas version 8.
3. The GET returns version 7.
4. The browser constructs a new `EventSource`; its initial last-event ID is empty.
5. Event 42 has already been published to the in-process bus.
6. If the server only tails live events, the client remains on version 7 until reload.
7. If an empty ID means “replay from the beginning,” the client re-applies historical appends to a fully hydrated snapshot and can duplicate state.

Native `EventSource` starts with an empty last-event ID and only accepts a URL plus `withCredentials`; it cannot receive an application-supplied initial `Last-Event-ID` header. Automatic `Last-Event-ID` applies to reconnections of the same object, not a new object after a snapshot request. [WHATWG EventSource specification](https://html.spec.whatwg.org/multipage/server-sent-events.html).

Fix:

- Add `stream_seq` to `GET /studies/{id}`.
- Read the restore payload and `stream_seq` from one consistent Postgres snapshot, preferably a short `REPEATABLE READ` transaction. Ordinary multi-query `READ COMMITTED` restore is not sufficient.
- Open the initial stream as `/events?after={stream_seq}` or use a fetch-based SSE client that can set the header.
- The SSE module should:
  1. Register its wake channel.
  2. Replay persisted events with `seq > after`.
  3. Record the replay high-water mark.
  4. Consume wakeups and query Postgres again after that high-water mark.
- If the requested sequence is older than the retention horizon, emit `stream.reset` and force a fresh snapshot.

The restore payload must also include the active run and pending jobs so the first `chat.sync` is interpreted against the right run.

#### C2. `run_events.id bigserial` is not a safe stream order

The schema uses a global `bigserial` and the client drops every event whose ID is not greater than the last applied ID ([§4.2](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:307), [§5.3](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:454)).

Sequence values are allocated before commit and are not commit ordering:

1. Illustrator transaction A obtains ID 100, then stalls.
2. Composer transaction B obtains ID 101, commits, and emits.
3. Client applies 101 and records `lastApplied = 101`.
4. A commits and emits 100.
5. The reducer drops 100, permanently losing a valid illustration replacement.

“One active run” does not prevent this: `canvas_jobs`, interaction commands, Plan acceptance, memory commands, and the active run may all commit against the same Study.

Fix:

- Add a per-study `event_seq bigint`.
- Allocate it while holding the Study row lock, in the same transaction as the state mutation and event row.
- Enforce `UNIQUE(study_id, event_seq)`.
- Use `event_seq` as the SSE `id`.
- Require `event.seq === state.streamSeq + 1`.
  - `≤ current` means duplicate and can be dropped.
  - `> current + 1` means a gap; do not apply it. Reconnect/replay or fetch a new snapshot.
- Keep the global `bigserial` only as an internal PK if desired.

The same Study lock should serialize `canvas_version` increments.

#### C3. `chat.sync` is underspecified and can reorder or erase text

`chat.sync` is mentioned but absent from the event vocabulary and has no ordering contract ([§4.4](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:381)).

Concrete reconnect race:

1. Client disconnects after rendering `"Hel"`.
2. Server accumulates `"Hello"`.
3. Reconnect subscribes to live deltas.
4. Delta `"!"` is delivered.
5. Server then sends a previously captured `chat.sync = "Hello"`.
6. Reducer replaces `"Hel!"` with `"Hello"` and loses `"!"`.

A second race occurs when the run completes between durable replay and `chat.sync`: the client can receive the final `chat.message` and then a stale sync that resurrects a “typing” assistant message.

Fix:

- Define both events explicitly:
  - `chat.delta {run_id, offset, text}`
  - `chat.sync {run_id, text, through_offset}`
- Give each run a monotonically increasing character or chunk offset.
- Establish a per-connection sync barrier: replay durable events, capture/send sync, then release buffered live deltas.
- Reducer rules:
  - Sync replaces only the partial text for the same running `run_id`.
  - Drop deltas wholly covered by `through_offset`.
  - Append only contiguous offsets; a gap requests another sync.
  - Durable `chat.message` clears the partial buffer.
- Send sync only when the run is still running after durable replay.
- Keep `chat.delta` and `chat.sync` without durable SSE IDs; they use their own offset space.

Persisting every token is unnecessary. An optional throttled `runs.partial_assistant_text` update would improve crash recovery, but is not required for correctness.

#### C4. The patch engine has no concurrency or command-idempotency contract

`apply_patch(study_id, operations, origin)` has neither an expected canvas version nor an operation ID ([§4.3](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:371)).

This creates three failures:

- Two concurrent patches can read the same version and both attempt to produce the next version.
- An illustration job can replace a block after that placeholder has already been revised for another reason.
- A repeated Composer tool call or provider/tool retry can append the same batch twice. Client event idempotency cannot undo duplicate server commits.

Cancellation is also only in-memory. If an urgent interaction commits and the process dies before setting the token, the durable fact and run state disagree.

Fix the interface by making a patch an explicit command:

```text
PatchCommand {
  command_id,
  study_id,
  run_id?,
  origin,
  expected_canvas_version,
  operations[
    Replace { block_id, expected_revision, payload },
    InsertAfter { block_id, expected_revision, ... },
    Append { ... }
  ]
}
```

Then:

- Lock the Study row.
- Return the prior receipt when `command_id` already exists.
- Reject stale `expected_canvas_version` or block revision.
- Atomically update blocks, canvas version, patch-command receipt, and event row.
- For job completion, require matching `job_id`, pending status, and placeholder revision.
- Persist `cancel_requested_at` on `runs`; the in-memory token is only an acceleration mechanism.
- Define “current batch” precisely: a patch transaction that obtained the Study lock before cancellation may finish; a patch beginning afterward is rejected.

#### C5. “Exact restore” does not currently restore exact visible state

`GET /studies/{id}` only promises transcript, blocks, and topic strip. But visible state also lives in:

- `interaction_events`: quiz answer, revealed explanation, predict-reveal state.
- `runs`: active/failed/cancelled state.
- `canvas_jobs`: pending/degraded job state.
- Run events: action chips such as “Start first lesson.”
- In-flight chat accumulator.

Concrete failure:

1. Learner answers a quiz.
2. UI reveals the answer optimistically.
3. Learner reloads.
4. The block payload is unchanged and restore does not read `interaction_events`.
5. The quiz appears unanswered.
6. A “Start first lesson” chip derived only from an old run event can disappear as well.

That violates the closed exact-resume requirement.

Fix:

- Define `StudyRestore` as a canonical read model containing:
  - messages;
  - current blocks;
  - interaction projection for current block revisions;
  - active run;
  - partial-chat metadata if available;
  - pending/current canvas jobs;
  - durable available actions;
  - topic strip;
  - source statuses;
  - `stream_seq`.
- Add replayable `interaction.recorded`.
- Derive action chips from current Plan/Topic/Study state and include them in restore; events should notify about actions, not be their only storage.
- Do not call optimistic quiz reveal “safe.” Reveal on a successful local POST, or show a pending state and roll back on stale revision/rejection.

#### C6. The Plan representation exposes unaccepted revisions

The spec says every new `plan_versions` snapshot is written in the same transaction as updating current `plan_items`, while `plans.accepted_version` may still point at an older accepted revision ([§4.2](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/NEBULA_V2_SPEC.md:309)).

Failure:

1. Topic has accepted Plan version 2.
2. Tutor proposes version 3.
3. Version 3 snapshot is persisted and `plan_items` are updated in place.
4. `accepted_version` remains 2 pending user acceptance.
5. Topic dashboard and context projection query current `plan_items`.
6. They expose version 3 before acceptance, potentially retiring or reordering covered items.

This contradicts “agent-proposed revisions stay proposals until accepted” and “no silent mutation.”

Fix one of these ways:

- Preferred MVP shape:
  - `plan_items`: identity only (`id`, `plan_id`, `item_key`, `retired_at`).
  - `plan_versions.snapshot`: immutable content containing durable item IDs.
  - `plans.latest_version` and nullable `accepted_version`.
  - Dashboard and injection read the accepted snapshot; planning Study reads the latest proposal.
  - Coverage continues to FK to identity rows.
- More normalized alternative: immutable `plan_version_items`.

Also enforce a composite FK from `(plan_id, accepted_version)` to `plan_versions(plan_id, version)` and checks tying accepted status, Topic ownership, and accepted version together.

### Important

#### I1. `409` while active is correctness-safe but product-lazy

Serializing execution is correct; rejecting learner speech is not a strong fit for a conversational tutor.

Failure:

1. Composer is generating a six-block segment.
2. Learner types “stop—use a concrete example.”
3. POST returns 409.
4. Unless the frontend preserves the draft perfectly, the message is lost.
5. Even if preserved, the learner must manually resend after several seconds while obsolete content continues arriving.

Recommended fix:

- Keep one **executing** run per Study.
- Accept messages with a client-generated idempotency key and return `202`.
- Store them as queued turns/runs.
- After the current batch/run completes or cancels, promote the next queued turn.
- A new learner message may request cancel-after-batch just like an urgent quiz repair.

If queueing is rejected for MVP, the minimum acceptable contract is: disable submission while running, preserve the draft, show why it is blocked, and offer automatic send-after-completion. A raw 409 is insufficient.

#### I2. Nested `composer.run()` is supported, but the spec omits the required mechanics

This pattern is not fighting Pydantic AI. Agent delegation from a parent tool is an explicitly supported pattern, including calling the delegate with `usage=ctx.usage`. [Pydantic AI multi-agent patterns](https://pydantic.dev/docs/ai/guides/multi-agent-applications/).

However:

- The child’s raw events do not automatically appear in the parent’s event stream.
- The parent tool remains pending while Composer runs.
- Tutor chat normally pauses during the tool.
- Shared usage limits must be passed explicitly.
- Tool availability may need to change after adoption or source readiness within the same Tutor run.

Fix:

- Use Tutor `run(event_stream_handler=...)` or `run_stream_events()` for parent text/tool events; these APIs run through tool calls rather than terminating on early text. [Pydantic AI event streaming](https://pydantic.dev/docs/ai/core-concepts/agent/).
- Pass the application event emitter to Composer dependencies. Composer patches are application events, not forwarded Pydantic events.
- Call `composer.run(..., usage=ctx.usage, usage_limits=...)`.
- Use a per-step filtered toolset. Pydantic AI’s filtering is evaluated ahead of each step, which can support state changes during a run if dependencies are refreshed. [Pydantic AI toolsets](https://pydantic.dev/docs/ai/tools-toolsets/toolsets/).
- Compute `CompositionReport.status`, block IDs, and failures from committed receipts. The model may supply semantic “addressed objectives,” but it must not report what was committed.
- Pin one tested stable Pydantic AI release for the prototype. The current v1 lock is 1.94.0 ([uv.lock](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/backend/uv.lock:2538)); do not leave the architecture-sensitive dependency as an unbounded `>=`.

#### I3. The compaction trigger measures the wrong thing and fires too late

Provider-reported input usage for a whole Tutor run may include:

- repeated Tutor requests after tools;
- the large Composer prompt/schema;
- Planner delegation;
- other nested calls when usage is shared.

Thus a teaching turn can cross the threshold even when the Study history is short. Conversely, checking only after the run means the first oversized request has already happened.

Fix:

- Trigger based on the projection builder’s estimated recent-history budget, not aggregate run input.
- Track usage for the first Tutor request separately as calibration.
- Use a conservative character/message budget if you do not want a tokenizer.
- Compact after a run with substantial headroom before the hard limit, or before the next run when the tail exceeds its budget.
- Serialize summary updates against new run creation so a new projection cannot race a compaction write.
- Continue preserving whole tool-call/result pairs; Pydantic explicitly warns that broken pairs produce provider-invalid history. [Pydantic AI message-history processing](https://pydantic.dev/docs/ai/core-concepts/message-history/).

#### I4. Run ordering is incorrectly based on UUID v4

The index `runs(study_id, id DESC)` assumes the v4 UUID identifies chronology. It does not. The retention phrase “older than `summary_through_run_id`” has the same problem.

Fix:

- Add `run_seq bigint`, unique per Study, allocated under the Study lock.
- Use `runs(study_id, run_seq DESC)`.
- Store `summary_through_run_seq`.
- A UUID may remain the public run identifier.

Similarly, add `client_message_id` for idempotent message POST retries.

#### I5. Several database integrity holes remain

The “root aggregate user IDs” do not ensure cross-root ownership consistency. A Study can reference another user’s Topic; a Source’s `user_id` can disagree with its Study or Topic; Topic notes can disagree with their user.

Fix with composite ownership FKs where practical, for example `(topic_id, user_id) → topics(id, user_id)`, plus corresponding unique keys.

Other missing schema details:

- `studies.language` or equivalent output-language column.
- Original Source `storage_key/path`; assets alone cannot reparse or recover the upload.
- `source_pages UNIQUE(source_id, number)`.
- `source_assets UNIQUE(source_id, page_number, idx)`.
- Structured `error_code`, `error_detail`, `started_at`, and `completed_at` on jobs/runs/sources.
- Run statuses for queued, cancel-requested, cancelled, failed-interrupted.
- `accepted_version` integrity noted in C6.
- If mutable Plan positions survive, `UNIQUE(plan_id, position) DEFERRABLE`.

The users table itself is worth keeping; the missing part is enforcing its claimed ownership invariant.

#### I6. `interaction_events` is not yet a safe pending queue

A single nullable `consumed_at` cannot represent claim, delivery, failure, and retry.

Failure:

1. Run projection selects a wrong-answer event.
2. It marks the event consumed.
3. The process fails before the Tutor acts.
4. Startup marks the run failed.
5. The repair signal never appears again.

Fix:

- Add `claimed_by_run_id`/`claimed_at`.
- Mark successfully consumed only when the consuming run completes.
- Release or redeliver claims belonging to failed/interrupted runs.
- Treat delivery as at-least-once; the stable event ID lets the projection and tools avoid duplicate effects.
- Startup must scan unclaimed urgent events and schedule their runs.
- Commit the interaction, replay event, and queued run atomically where possible.

#### I7. Detached task and job lifecycle is incomplete

Detached asyncio tasks remain reasonable for the local MVP, but the lifecycle needs more than “startup marks running failed.”

Missing cases:

- `canvas_jobs.status='queued'` survives a crash but is neither resumed nor marked failed.
- Source parsing can remain `processing` forever; it has no equivalent sweep.
- A task exception can disappear unless strong references and callbacks are retained.
- Multiple Uvicorn workers would split the bus and task registry.
- Shutdown behavior is unspecified.
- A stale illustration job can overwrite a newer block revision.

Fix:

- Own tasks through the FastAPI lifespan using a task group or strong task registry.
- Explicitly enforce one application worker for this design.
- On shutdown, request cancellation, allow short graceful completion, then persist interrupted states.
- Sweep queued and running illustration/source work; either resume idempotently or fail visibly.
- Store job error, timestamps, and expected block revision.
- Do not attempt to resume a mid-Composer agent graph in MVP; mark it interrupted and preserve committed patches.

#### I8. The TanStack Query + reducer split lacks a lifecycle contract

The split is good, but “hydrate once, then SSE only” is not enough.

Problems:

- A background Query refetch must not overwrite newer reducer state.
- `topic.updated`, coverage, title, and Plan events leave library/topic Query caches stale.
- On a stream gap, the reducer needs a supported full replacement path.
- A cached Study snapshot must not be treated as a fresh stream baseline.

Fix:

- Fetch a fresh Study snapshot on every Study mount.
- Initialize the reducer exactly once from that response and cursor.
- Do not rehydrate it from ordinary background refetches.
- On `stream.reset`, sequence gap, or reducer validation failure, close the stream, fetch a fresh snapshot, atomically replace state, and reconnect from its cursor.
- Invalidate/update library and Topic query keys on relevant events and commands.
- Make command responses receipts, not an accidental second canonical writer.

#### I9. Reopening can accidentally replay the signature animation

The page initially has no restore data. If it renders centered chat while loading and later hydrates existing blocks, it can animate a reopened Study as though the first canvas patch just arrived.

Fix:

- Use explicit phases: `loading`, `chat_only`, `split`.
- Render a loading shell until restore completes.
- If the snapshot has blocks, mount directly in `split` with motion `initial={false}`.
- Only transition `chat_only → split` for the first live/replayed patch received after an empty snapshot.
- Guard against duplicate streams under React Strict Mode with a connection generation token and proper cleanup.

#### I10. Hand-mirrored event types are already the wrong tradeoff

An exhaustive switch only proves exhaustiveness against the frontend’s local union. If the backend adds `interaction.recorded`, TypeScript still compiles because the local union does not know that event exists.

Fix:

- Define the complete event envelope as a backend Pydantic discriminated union.
- Publish its JSON Schema/OpenAPI component.
- Generate the TypeScript union in CI.
- Fail CI if the generated artifact changes unexpectedly.
- Add `protocol_version` to the envelope and a runtime unknown-version/reset path.

The vocabulary also needs `chat.sync`, `heartbeat`, `stream.reset`, `interaction.recorded`, and likely `study.updated`. Error payloads should carry `code`, safe message, `retryable`, and optional correlation ID.

#### I11. The SVG sanitizer contract is too weak for inline injection

Banning scripts, event attributes, `foreignObject`, and external refs is necessary but not sufficient. Inline SVG can also contain `<style>`, CSS selectors affecting surrounding DOM, URL-valued attributes, animation, `<use>`, namespace tricks, excessive path/node counts, and ID collisions.

Fix:

- Parse XML with DTD/entities/network access disabled.
- Allowlist elements, attributes, token classes, and numeric ranges.
- Forbid `<style>`, animation, links, arbitrary inline style, external/resource URL attributes, and unapproved filters.
- Namespace IDs per block and validate every internal reference.
- Cap serialized bytes, nodes, path commands, coordinates, and nesting.
- Re-sanitize in the browser with a tightly configured SVG DOMPurify profile before `dangerouslySetInnerHTML`; DOMPurify explicitly supports SVG and denylisting tags such as `style`. [DOMPurify project documentation](https://github.com/cure53/DOMPurify).
- Add CSP as defense in depth, not as the sanitizer.

With that contract, inline SVG is acceptable for this local-first project.

#### I12. Recharts does not implement the required expression form

Section 2 allows a chart block to contain data **or an expression**, while §5 only names Recharts. Recharts renders series; it does not safely parse and sample arbitrary model expressions.

Fix:

- Validate the expression server-side with a strict AST allowlist.
- Sample it into bounded numeric points before persistence.
- Send only numeric series to Recharts.
- Preserve the original expression as display metadata if useful.
- Enforce point, series, label, and domain caps.

This keeps Recharts simple and prevents recreating the v1 client-side expression sandbox.

#### I13. The latency targets are plausible only under narrower conditions than stated

Actual free-form path:

1. POST commits Study, user message, run, and `run.started`.
2. Browser navigates.
3. Browser fetches restore and opens SSE.
4. Run builds the DB projection.
5. Tutor sends a model request with instructions and tool schemas.
6. Tutor decides to call `compose_canvas`.
7. Composer sends a cold request with roughly 11–16k tokens of prompt plus schemas.
8. Composer must finish a complete tool-call argument for the first block batch.
9. Pydantic validates; the patch module locks/writes/commits.
10. SSE tails the event; React reduces and renders it.

Hidden costs:

- A tool-only first Tutor response produces no chat token.
- Tutor chat is paused while the nested Composer tool runs.
- Each additional Composer patch normally implies another model step.
- A final Composer report and Tutor continuation add more model requests.
- Prompt caching helps only after an exact cached prefix has been established.
- Validation correction immediately breaks the 2–4 second target.
- Source ingestion is a separate, slower class.

Therefore:

- `<1s first chat token` is not guaranteed by this control flow.
- `2–4s first block` is a reasonable warm-path target for free-form, one cheap first block, no retry, and a suitably fast provider—not a general SLO.

Fix:

- Define latency from user submit, not provider request start.
- Measure p50/p95, cold/warm, free-form/source, and valid-first-try/retry separately.
- Start the detached run immediately after the POST transaction commits.
- Return the new Study bootstrap snapshot and cursor from POST to avoid an extra initial GET.
- Stream any Tutor text parts that precede or accompany the tool call.
- Require the Composer’s first patch to be one cheap complete block.
- Keep the Composer’s static prefix exact and cacheable.
- Prototype with the real selected provider; `TestModel` cannot validate these targets.

#### I14. The source-first run lifecycle is missing

`POST /studies` both creates a processing Source and “starts the first run,” while the Tutor must not claim Source knowledge before it is ready.

The spec does not say whether that run:

- waits for parsing;
- responds without the Source and ends;
- stays active while parsing;
- or automatically restarts on `source.ready`.

Fix:

- For a Study whose first message depends on an uploaded Source, create a queued run.
- Parse the Source in a persisted ingestion job.
- On `ready`, atomically promote the queued run and build its projection with the Source.
- On failure, fail the queued run visibly and allow the learner to continue without the Source.
- Treat slide latency as a separate SLO.
- Store the original file atomically under an application-generated storage key.

#### I15. The HTTP and failure interface is incomplete

Before build, specify:

- Problem-detail shape for HTTP errors.
- SSE failure taxonomy and retry behavior.
- Idempotency keys for messages, interactions, Plan accept, and lesson launch.
- Run retry semantics.
- Study title generation and `study.updated`.
- Whether soft-deleted objects have restore routes.
- How a zero-Plan Topic creates a new Study; `/topics/{id}/lessons` is awkward for that valid case.
- Double-click behavior for starting a lesson.
- At least one of `message` or `file` required on Study creation.
- CORS allowed origins, trusted hosts, cookie/auth posture, and asset access policy.
- Upload MIME sniffing, decompression/page/shape limits, and parser timeouts.

### Minor

#### M1. Fixed query-count ceilings are premature

“No N+1” is a good invariant. “Restore equals exactly three queries” already conflicts with exact restore, interactions, jobs, actions, Source status, and Topic strip.

Replace fixed numbers with:

- bounded query count independent of row count;
- endpoint performance tests;
- explicit read-model queries;
- no lazy ORM loads.

#### M2. `(id, revision)` memoization is slightly too narrow

Block payload changes should always bump revision, but quiz state and other view projections can change without changing the authored block revision. Include an interaction/view-state version in memo comparison, or keep interaction state local to the block renderer.

Also, the Canvas parent still re-renders when the reducer changes; memoization prevents expensive child rendering, not the parent render itself.

#### M3. Soft-delete semantics are not connected to disk assets

A future hard purge cannot “lean on CASCADEs” for filesystem files. It needs an asset garbage-collection step. Decide whether a soft-deleted Source remains available to existing block references and whether direct asset URLs remain valid.

#### M4. Model-message compatibility needs a fallback

Dual transcript storage is good, but serialized Pydantic AI messages may become unreadable after an upgrade. Store a message-schema/framework version and fall back to rebuilding a reduced conversational history from `study_messages` plus canonical state rather than making an old Study unopenable to the agent.

Also bound persisted tool results; whole-deck excerpts can make `model_messages` much larger than the stated estimate.

#### M5. Dev ergonomics are missing

Add:

- one deterministic seeded Topic/Study;
- a small sample PPTX/PDF;
- a fake-model mode using `FunctionModel`;
- an event-log replay page or script;
- reset commands for DB plus local assets;
- golden stream fixtures shared by backend and frontend tests.

These will materially shorten seam debugging.

## Process-crash behavior the protocol should guarantee

Once C1–C4 are fixed:

- **Before patch transaction:** nothing visible; run later becomes failed/interrupted.
- **During transaction, before commit:** rollback; no event; run becomes failed/interrupted.
- **After patch/event commit, before bus wake:** snapshot and replay contain the patch. A DB-tail poll or reconnect recovers it.
- **After wake, before network send:** replay recovers it.
- **After browser receives it but before reducer applies:** reducer errors must trigger snapshot reconciliation; a thrown handler does not itself force EventSource to reconnect.
- **During assistant finalization:** assistant `study_messages` row, run terminal status, and `chat.message`/`run.completed` events must be one transaction. Otherwise restore can show a final answer while the run remains active, or vice versa.

The in-process bus should carry only “Study S may have new durable events,” not the authoritative event payload.

## 2. Stronger-alternative proposals

| Current choice | Materially stronger option | Benefit | Tradeoff / switching cost |
|---|---|---|---|
| Native `EventSource` wrapper | `@microsoft/fetch-event-source` or a small fetch-SSE adapter | Initial `Last-Event-ID` header, visible HTTP status, AbortController, custom headers, observable heartbeat, controlled retry/reset | Low: roughly one stream module. You must implement retry policy rather than relying entirely on the browser |
| Hand-mirrored TS events | Generate TS from the backend Pydantic event union | Removes the highest-drift cross-language contract; CI catches new event kinds | Low–medium: schema export and generation script |
| Mutable `plan_items` + immutable snapshots | Identity-only items + immutable JSONB versions + accepted pointer | Eliminates dual-write divergence and makes proposal/acceptance semantics explicit | Low now, high after implementation; switch before migration 0001 |
| Unbounded `asyncio.Queue` fan-out | Bounded AnyIO memory streams carrying wakeups, with Postgres log tailing | Slow clients cannot consume unbounded memory or block run execution; reconnect is cheap because events are durable | Low. `sse-starlette` already builds on AnyIO and supports send timeouts/pings [official project](https://github.com/sysid/sse-starlette) |
| Inline sanitized SVG | Serve SVG as isolated `<img>` assets | Stronger browser isolation; script and DOM interaction surface is much smaller | Medium; parent theme variables no longer flow into the image and accessibility/theming need extra work |
| Detached tasks | DBOS/Temporal-style durable execution | True mid-workflow recovery | High and unjustified for this local MVP. Do not switch unless deployment requirements change |

I would adopt the first four. I would keep inline SVG with the hardened sanitizer rather than switch to `<img>` for MVP. I would not adopt a durable workflow framework.

## 3. Simplifications

| Simplification | What it saves | Risk |
|---|---|---|
| Defer `source_pages.ts` and its GIN index until large-source retrieval ships | Migration, ingestion maintenance, index write cost, FTS tests | Later migration/build; trivial at local data scale |
| Either omit delete from MVP or implement only soft delete + restore | Purge semantics, filesystem GC, cascade testing, trash UI | No immediate permanent-delete function |
| Use identity-only `plan_items` plus JSONB version snapshots | Mutable/snapshot synchronization, position-shift logic, several integrity constraints | SQL cannot directly query current item content; current access patterns do not require it |
| Make the persisted job module illustration-specific | Generic job kinds, generic dispatch, premature adapter seams | Rename/migration if a second async block filler appears |
| Defer elaborate Plan revision diffs | Snapshot pair loading, diff edge cases, motion/UI work | Users see the full proposal but not polished added/moved/removed highlighting |
| Enforce one Study-owned Source in MVP | Source-selection policy, multi-source manifests, ambiguous grounding | Supplemental files require replacement or a later milestone |
| Replace fixed query-count targets with “bounded/no N+1” tests | Brittle test maintenance and query-count gaming | Slightly less prescriptive performance documentation |
| Derive action chips from canonical state | Event-only UI state and replay logic | Requires a small server-side action projection |

I would not simplify away stable block IDs, the event log, exact restore, visible degradation, dual transcripts, Plan acceptance, Topic memory, or persisted illustration jobs. Those match the prior do-not-cut list ([consultation](/Users/estefanotuyama/coding/Personal_workstation/projects/nebula/docs/2026-07-18-sol-agent-architecture-consultation.md:749)).

## 4. Audited and would not change

- One Tutor as sole learner-facing voice.
- Tutor + Composer + Planner + Illustrator cast.
- Nested Composer delegation, once usage, event emission, and report reconciliation are explicit.
- Postgres-built projection rather than accumulated browser/model history.
- Whole-turn Pydantic message history with intact tool-call/result pairs.
- Dynamic toolset filtering by Study state.
- One multiplexed SSE stream per Study.
- `sse-starlette`.
- Commit-before-emit and a durable replay log.
- One row per block with stable ID and revision.
- Integer block positions with a deferrable uniqueness constraint.
- One executing run per Study.
- Dual transcript storage: UI messages plus framework model messages.
- SQLAlchemy 2 async + asyncpg + Alembic.
- Run-loop-owned short sessions instead of route-scoped auto-commit sessions.
- Detached asyncio work plus visible startup reconciliation for this single-process local MVP.
- Persisted illustration placeholders/jobs and visible fallback.
- Local-disk Source storage for the MVP.
- Users/ownership scoping before auth, provided cross-owner integrity is enforced.
- TanStack Query for request/response state plus a per-Study live reducer.
- No global frontend state library.
- Recharts for bounded numeric series.
- Framer Motion for the signature layout transition.
- Block memoization based primarily on stable ID/revision.
- Server-authored SVG rendered inline, conditional on the stricter sanitizer.
- Real-Postgres tests.
- `FunctionModel` for scripted agent-loop tests and `TestModel` for simple wiring/tool-availability tests. `TestModel` procedurally calls tools and cannot validate semantic routing, pedagogy, latency, or provider behavior; official guidance makes that limitation explicit. [Pydantic AI testing guide](https://pydantic.dev/docs/ai/guides/testing/).
- Reuse of the v1 PPTX/PDF parser, with explicit resource limits and non-silent failures.

The architecture is close. The necessary pre-build hardening is concentrated: define the ordered stream protocol and restore read model, make patch commands idempotent/conditional, and replace the Plan dual-write representation. Once those are closed, most of the remaining section 4–5 choices are strong enough to ship.