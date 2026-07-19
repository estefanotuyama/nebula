# Phase 13 — Hardening, latency, dev ergonomics, README

**Goal:** the build earns "production rigor visible in the code": crash matrix proven, latency measured against targets, dev ergonomics complete, and the repo presentable to a stranger.
**Normative spec sections:** §4.4 (crash matrix), §4.8 (latency targets + dev ergonomics), §6.2 (budget line), §6.4 (observability), §7.4 (stop condition — reviewed after this phase).

## Deliverables

- **Crash-matrix suite:** scripted process-kill/fault-injection tests (or the closest deterministic equivalents) for each §4.4 stage: pre-transaction, mid-transaction, post-commit-pre-wake, post-wake-pre-send, post-receipt-reducer-error → each recovers per the matrix. Where a stage is already covered by a phase 3/7 test, reference it instead of duplicating.
- **Latency measurement harness** (not CI): a small script driving the warm path, reporting p50/p95 from user submit for TTFT and time-to-first-block, free-form vs source split (§4.8). Built and dry-run under `FAKE_MODEL=1`; the real-provider run happens at **Checkpoint C** (BUILD_PLAN), where the numbers get recorded vs the "first token <1s, first block 2–4s" warm free-form targets. No gating — measurement and honesty.
- **Dev ergonomics** (§4.8 M5, completing what phases left): `make seed` (one Topic + Study + sample-deck source), `make reset-db` (DB + assets), `FAKE_MODEL=1` mode verified across all surfaces, golden fixtures regeneration documented.
- **Cost visibility:** per-role usage from `runs.usage` surfaced (a simple query/script or Logfire view) against the §6.2 budget line (≤$1.00/study p50).
- **README rewrite:** portfolio-grade — what it is, the demo GIF placeholder, architecture sketch, the spec as the deep-dive link, honest status, setup in ≤5 commands, CI badge.
- **Final truth pass:** CLAUDE.md against the real repo (commands, map, conventions); `.env.example` audit; delete any stubs/dead flags left by earlier phases (each deletion listed).
- Logfire: confirm dev/prod environments split and `study_id`/`run_id`/`role` attributes present on real traces (§6.4).

## Out of scope

- New features of any kind. Public deploy, auth, abuse controls ([LATER], §6.5). Eval harness (§6.3 — pre-ship gate, its own decision after real use).

## Definition of done

- [ ] Crash-matrix suite green; every §4.4 stage mapped to a test in a short table inside this file's PR/commit description.
- [ ] Latency harness runs clean under `FAKE_MODEL=1` (real numbers land at Checkpoint C).
- [ ] `make seed`, `make reset-db`, `FAKE_MODEL=1` all work from a clean clone by following README alone (driver executes the README literally).
- [ ] README review: no invented claims, no victory laps, honest beta framing (CAREER.md constraint).
- [ ] `make verify` green; CI green.

## Verification (phase-specific)

- The clean-clone test is the verification: clone → README → studying in fake-model mode without touching the driver's memory of the repo.
- Read the README as a recruiter would (5 minutes): does it say what this proves?

## Post-phase

Stop-condition review against spec §7.4 with Estéfano. Remaining criteria (real studying, EXP-1 decision, evals, case study + demo video) are use-and-write work, not build phases.
