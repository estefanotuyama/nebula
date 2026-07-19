# Phase 12 — Compactor, library polish & soft delete

**Goal:** long studies stay healthy (visible auto-compaction), and the product surface gets its remaining [MVP] affordances: library polish, soft delete with undo, study titles.
**Normative spec sections:** §3 "Auto-compaction" + `StudyThreadSummary` contents, §4.5 (compaction trigger, revised per audit I3), §4.2 (deletion & retention), §4.6 (delete/restore routes), §6.1 (Compactor model row), §5.6 (toasts), §1 (Home/library).
**Also normative:** `docs/PROMPTING.md` — every system prompt, tool docstring, tool return, and inter-agent message in this phase follows it; the driver verifies against its checklist.

## Deliverables

- `agents/compactor.py`: plain model call, no tools (§3 — model-assisted infrastructure, not an agent); `deepseek:deepseek-v4-flash` thinking off, `gpt-5.4-nano` fallback (§6.1); produces the structured `StudyThreadSummary` (answered questions, seen explanations/analogies, demonstrated understanding + misconceptions, open loops, still-relevant block ids).
- **Trigger per §4.5:** the projection builder's own estimate of the recent-turn tail (character-based budget, configurable threshold in settings; first Tutor request's provider-reported input tokens as calibration — log the calibration). Runs post-run with headroom; serialized against new-run creation; always preserves whole tool-call/result pairs.
- Persistence: `studies.thread_summary` + `summary_through_run_seq`; projection builder consumes the summary + post-summary runs (phase 8 left the slot); DB transcript untouched (invariant 6 is UI-level).
- `study.compacted` event + §5.6 toast ("condensed the earlier conversation — the full transcript is untouched").
- Soft delete/restore: `DELETE /studies/{id}` (+ topics, sources) setting `deleted_at`, `POST …/restore`, undo toast; library/dashboard queries filter (indexes are already partial on it); no trash UI (§4.6).
- Study titles: derived deterministically from the first user message (truncated) at creation; `PATCH`-less — Tutor may retitle via a `study.updated`-emitting service call only if §3's tool surface already allows it (it does not — so deterministic only; note this as the decision).
- Home/library polish (§1): topics + standalone studies by recency, clean cards, empty states; Topic dashboard already exists (phase 9) — visual pass only where needed.

## Out of scope

- User-triggered `/compact` ([LATER]). Hard purge / retention pruning ([LATER]). LLM memory consolidation ([LATER]).

## Definition of done

- [ ] Pre-named tests, all green:
  - Trigger math: below threshold → no compaction; above → compaction of the oldest turns only, recent tail verbatim, tool pairs never split (fixture with tool calls at the boundary).
  - Serialization: a compaction in flight blocks new-run projection until the summary write lands (no race).
  - Projection consumes summary + post-summary runs; pre-summary `model_messages` no longer injected.
  - `study.compacted` replayable; reducer/toast handling (frontend test).
  - Soft delete: library excludes deleted; restore returns them; children survive (soft, not cascade); re-delete idempotent.
  - Compactor call is provider-free in tests (FunctionModel) and produces schema-valid `StudyThreadSummary`.
- [ ] Autonomous (`FAKE_MODEL=1`, lowered threshold): long scripted study → visible compaction toast → projection consumes the summary → reload shows the full transcript. The continuity feel-check is deferred to Checkpoint C (BUILD_PLAN).
- [ ] `make verify` green.

## Verification (phase-specific)

- Confirm the trigger measures the projection tail, not whole-run usage (§4.5's exact revision).
- Confirm the compactor has no tools and no product identity (§3's line).
- Check `.env.example` gained the threshold setting.
