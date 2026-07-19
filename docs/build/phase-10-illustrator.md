# Phase 10 — Illustrator & illustration jobs

**Goal:** the wow block ships: async agent-drawn SVG behind a placeholder, hardened by the allowlist sanitizer, with visible degradation and revision-safe swaps.
**Normative spec sections:** Appendix A (all of it — A6 + hardening addendum especially), §3 (Illustrator row, `queue_illustration` contract), §4.2 (`illustration_jobs`), §4.5 (task lifecycle), §5.4 (skeleton/degraded/failed UI), §6.1 (GLM-5.2 via Z.ai).
**Also normative:** `docs/PROMPTING.md` — every system prompt, tool docstring, tool return, and inter-agent message in this phase follows it; the driver verifies against its checklist.

## Deliverables

- `agents/illustrator/`: no-tools `Agent` returning `SvgArtifact`; prompt = Appendix A adapted to Nebula's theme tokens (A5: tokens only, dark-mode test) + allowed SVG subset + hard budgets + mandatory-fallback rule. Model: GLM-5.2 via Z.ai's OpenAI-compatible endpoint (new provider config in `core/config.py`; dep/base-URL details reported), fallback `google:gemini-3.5-flash` per §6.1.
- Composer tool `queue_illustration(request incl. mandatory pre-authored fallback)` → placeholder block immediately (status `pending`), `illustration_jobs` row.
- Job runner on the §4.5 task registry: run Illustrator → **server-side allowlist sanitizer** (A6 addendum: XML parsed with DTD/entities/network disabled; allowlisted elements/attributes/value classes; no `<style>`/animation/links/`<use>` tricks/inline style/URL-valued attributes; per-block ID namespacing with validated internal refs; hard caps on bytes/nodes/path commands/nesting) → validation failure feeds the error back, ≤2 retries → then **visible degrade**: swap to the pre-authored fallback (`degraded`, banner) — never silent.
- Swap goes through `apply_patch` with `origin=job`, matching `job_id` + `pending` placeholder at `expected_block_revision` (§4.3 — a stale job cannot clobber a revised block).
- Startup sweep already covers jobs (phase 3) — wire real re-dispatch/`interrupted` handling.
- Frontend: browser-side strict SVG-profile DOMPurify pass before `dangerouslySetInnerHTML` (§5.4 defense in depth); themed skeleton → animated swap; degraded banner text per §5.4.
- Composer/Tutor routing guidance: the when-to-draw rules (A1) land in the Composer's guidance; `illustration` remains never-quick.

## Out of scope

- No generic job framework (§4.2: deliberately illustration-specific). No SVG feature growth beyond the allowlist. No prompt-quality iteration loop (that's EXP territory / real use).

## Definition of done

- [ ] Sanitizer test suite (the security-critical one): `<script>`, event handlers, `<foreignObject>`, external refs, `<style>`, `<use>` tricks, inline style, URL-valued attributes, entity expansion, oversized payloads, deep nesting — all rejected; a legitimate token-compliant SVG passes; ID namespacing isolates two illustrations on one canvas.
- [ ] Pipeline tests: validation error → retry with error fed back (scripted) → second failure → fallback swap committed as `degraded` + `canvas.job` events; job targeting a since-revised block is rejected (stale `expected_block_revision`); restart mid-job → re-dispatch or `interrupted`, visibly.
- [ ] Renderer tests: pending skeleton, degraded banner, failed state, sanitized injection path (DOMPurify called — assert wrapper).
- [ ] Autonomous (`FAKE_MODEL=1`, scripted Illustrator output): placeholder lands mid-segment → sanitized SVG swaps in; scripted invalid SVG twice → visible fallback swap. The real GLM-5.2 run is deferred to Checkpoint B (BUILD_PLAN).
- [ ] `make verify` green.

## Verification (phase-specific)

- Read the sanitizer as an **allowlist** (any denylist shape is a finding).
- Confirm the swap path is `apply_patch(origin=job)` — no second writer.
- Dark/light render check of a produced SVG (A5).
