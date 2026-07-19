---
description: Run one phase of the Nebula v2 build loop (implement via codex, verify, commit, update state)
---

Execute exactly ONE iteration of the Nebula v2 build loop. The protocol and current state live in `docs/build/BUILD_PLAN.md` — read it first; it is authoritative over this file.

1. **Read `docs/build/BUILD_PLAN.md`.** Determine the next actionable row:
   - If the pre-phase-0 driver checklist is unchecked, do it yourself (no codex) and stop.
   - If a phase is `implementing` or `verifying`, resume it (its Session/Notes columns say where it stands).
   - Otherwise take the first `pending` phase.
2. **Launch the implementer.** Use the model from the phase table (default `gpt-5.6-terra`, Sol where marked) at reasoning effort `xhigh`, non-interactively, e.g.:
   `codex exec -m <model> "<BUILD_PLAN preamble, verbatim> Your work order: docs/build/phase-NN-<slug>.md"`
   Capture the session id; set the phase row to `implementing` with the session id immediately (so an interrupted session can resume).
3. **Verify** per BUILD_PLAN's four standard checks (DoD fresh, diff traceability, test honesty, standards) plus the work order's phase-specific checklist. Set status `verifying`. Run manual smoke items marked "(driver)" yourself using the browser/dev servers where applicable.
4. **Fix loop.** Send findings back into the same session: `codex exec resume <session-id> "<findings>"`. After ~2 failed rounds or a confused session: abandon, fold findings into the work order, relaunch fresh (escalate Terra→Sol per policy).
5. **Land it.** Commit as the driver (`type: summary` conventional commits, files split logically, no Co-Authored-By), push, confirm CI green.
6. **Update `docs/build/BUILD_PLAN.md`:** status `done`, commit hash(es), deviations log entries for anything that didn't go per the work order. If the phase changed commands/architecture/conventions, confirm `CLAUDE.md` was updated (it's part of DoD).
7. **Report and stop.** Summarize what landed, verification results, and deviations. Do not start the next phase — one phase per invocation. If this was phase 5, remind that EXP-1 is unlocked; if phase 13, propose the stop-condition review (spec §7.4).

Hard rules: the spec (`NEBULA_V2_SPEC.md`) is normative over work orders and code; never leave the repo red at a phase boundary; the implementer never commits; report failures honestly rather than working around them.
