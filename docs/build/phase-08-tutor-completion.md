# Phase 8 — Tutor completion: tools, projection, memory

**Goal:** the Tutor becomes the §3 Tutor: full tool surface (minus plan/source tools), the real context projection (digest + injection contract), both memory scopes with undo, and the doctrine-derived prompts as build artifacts.
**Normative spec sections:** §3 (cast table Tutor row, tool surface, context management, memory, injection contract), §4.5 (projection builder, per-step filtered toolsets), §4.6 (undo route), §4.2 (`learner_notes`).
**Also normative:** `docs/PROMPTING.md` — every system prompt, tool docstring, tool return, and inter-agent message in this phase follows it; the driver verifies against its checklist.

## Deliverables

- `agents/doctrine/`: the canonical tagged rules (`PED-*`, `VIS-*`) checked in, plus the compiled role projections (Tutor ~600–900-token operational tier; Composer 4.5–6k tier) as code-reviewed artifacts with tests asserting which tags survived (§4.1). Source: v1's teaching doctrine, re-tagged. *(If the doctrine file is missing or too thin for the tiers, STOP and report — the driver supplies it.)*
- Tutor tools completed: `inspect_canvas(≤10)`, `remember_note`/`resolve_note`, `mark_coverage` (coverage rows exist from phase 1; full plan wiring in phase 9 — tool validates targets exist), plus everything from phase 5.
- **Per-step filtered toolsets** (§4.5): standalone study → no Topic tools; no Source → no source tools; availability can change mid-run.
- **Canvas digest** (§3): per-block descriptors from narrow columns (never payloads); >~60 blocks → older stable regions collapse into section digests, latest 10–12 individually described.
- **Projection builder final** (§3's injection contract table + budget): static prompt + active tool schemas + state envelope (topic branch conditionally present — completed in phase 9) + digest + `StudyThreadSummary` slot (consumed for real in phase 12) + recent turns + pinned payload. Never-in-window list enforced by construction.
- **Memory machinery** (§3): both scopes, upsert by `(scope_id, concept_key, kind)`, resolve/supersede, deterministic ranking + injection caps (~10 user / ~12 topic), the scope razor in the Tutor prompt; every mutation → visible undoable `memory.updated`; `POST /memory/events/{event_id}/undo` restoring the pre-mutation row; frontend toasts with Undo (§5.6).

## Out of scope

- Plan/Topic tools (`draft_plan`, `adopt_plan`, `create_topic`, `start_lesson`) — phase 9. Source tools — phase 11. Compactor — phase 12 (the summary slot exists, empty).

## Definition of done

- [ ] Pre-named tests, all green:
  - Toolset filtering: standalone run exposes no topic tools; source tools absent without a source; availability flips mid-run after a state change (FunctionModel).
  - Digest: labels from columns only (no payload reads — assert query shape); collapse behavior at >60 blocks; `inspect_canvas` returns full payloads, caps at 10.
  - Memory: upsert dedupes per identity; NULL-safe across scopes (constraint already proven — service path now); ranking order per §3; caps enforced; undo restores the exact prior row; `memory.updated` events carry undo tokens.
  - Projection: token budget respected on a long fixture study; never-in-window items absent; injection contract matches §3's table for both study kinds.
  - Doctrine projections: tag-survival tests pass (which `PED-*` tags must appear in each tier).
- [ ] Autonomous (`FAKE_MODEL=1`): scripted `remember_note` flow → toast with Undo → the note appears in a new standalone study's projection. The real-provider feel-check is deferred to Checkpoint B (BUILD_PLAN).
- [ ] `make verify` green.

## Verification (phase-specific)

- Read the projection builder against §3's table cell by cell, both columns.
- Confirm digest queries touch no `payload` column (Logfire span or query inspection).
- Prompt sizes measured and recorded in BUILD_PLAN notes vs §3's budgets.
