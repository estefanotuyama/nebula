# Phase 1 — Schema, migrations & constraint suite

**Goal:** the complete §4.2 data model in Postgres, with every business rule the database enforces proven by a test.
**Normative spec sections:** §4.2 in full (conventions, tables, integrity, index plan, deletion & retention). §4.3/§4.4 only for column semantics referenced by tables.

## Deliverables

- SQLAlchemy 2.0 models in their domain packages (per §4.1: `studies/models.py`, `runs/models.py`, `canvas/models.py`, `topics/`, `plans/`, `memory/`, `sources/`; `users` in `core` or its own tiny module — implementer's call, report it). Cross-module imports use the `TYPE_CHECKING` guard (v1 convention).
- Every table, column decision, FK/`ON DELETE` rule, CHECK, partial unique, composite FK, and deferrable constraint from §4.2's tables — including the index plan (each index tied to its named query; nothing extra).
- Alembic migration 0001 (autogenerate then hand-review; one head).
- `users` get-or-create at startup + a `current_user` dependency (§4.2: users-without-auth day one; ownership scoping in service-layer base queries begins here).
- Constraint test suite `backend/tests/test_schema_constraints.py` (or split by domain).

## Out of scope

- No services, routes, or business logic beyond `current_user` + the startup get-or-create. No seed data. No FTS column (deferred wholesale, §4.2).

## Definition of done

- [ ] `make backend-migrate` applies from an empty DB.
- [ ] Pre-named constraint tests, all green:
  - learner_notes NULL-safe uniques: duplicate user-scope row rejected; duplicate topic-scope row rejected; same `(concept_key, kind)` allowed across scopes; `CHECK ((scope='user') = (topic_id IS NULL))` enforced both ways.
  - Deferrable block position: insert-shift succeeds within one transaction; a genuine duplicate position still fails at commit.
  - One active run per study (partial unique); one accepted plan per topic (partial unique).
  - Composite-FK ownership: a study pointing at another user's topic is rejected (same shape for sources and topic-scope notes).
  - Source single-owner CHECK; accepted-plan-has-home CHECK; enum CHECKs reject bad values.
  - `run_events(study_id, event_seq)` and `runs(study_id, run_seq)` uniques.
  - One closed attempt per `(block_id, block_revision)` partial unique.
  - Composite FK `plans(id, accepted_version)` → `plan_versions`.
  - CASCADE/SET NULL spot checks: deleting a study removes its messages/blocks/runs/events; deleting an origin study nulls `plans.origin_study_id`.
- [ ] `make verify` green.

## Verification (phase-specific)

- Walk §4.2's integrity table row by row against the migration SQL — every mechanism present, none invented.
- Walk the index plan the same way; flag speculative indexes (review-blocking per spec).
- Confirm types follow the conventions block (`text` not varchar, `timestamptz`, text+CHECK enums, uuid PKs).
