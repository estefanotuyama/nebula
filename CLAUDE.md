# Nebula v2 — Agent instructions

Conversational learning product: an agent (the Tutor) teaches on a live canvas beside the chat. FastAPI + Pydantic AI + Postgres backend, React 19 + Vite + TS frontend, SSE streaming.

**`NEBULA_V2_SPEC.md` is the constitution.** This file tells you how to work in the repo; the spec defines what the product is. On any conflict, the spec wins — stop and report, don't improvise. The build is phased: `docs/build/BUILD_PLAN.md` tracks state; your work order is `docs/build/phase-NN-*.md`. `notes/` is a gitignored scratch area for plans, status, and durable context between sessions (`notes/DEFERRED_WORK.md` lists work that was postponed on purpose, and why) — read it for context, but never treat it as authoritative and never put anything a reader of the repo would need there.

## The core rule: strive for simplicity

**Before choosing an approach, ask explicitly: what is the simplest thing that still fully accomplishes the goal?** Then justify every step away from that answer. This governs reasoning, not just output — overengineering is decided when the approach is picked, long before the first line is written.

Measure simplicity in moving parts and concepts, not lines of code. Prefer the boring, direct solution; add indirection, abstraction, or configurability only when a concrete present requirement forces it. If a solution feels clever, treat that as a warning rather than a win. If it has grown complicated, stop and try to delete half of it. Every convention below is an application of this rule.

## Commands

| Task | Command |
| --- | --- |
| Backend dev | `make bdev` (uvicorn) |
| Frontend dev | `make fdev` (Vite) |
| Database | `make backend-up` (Postgres 16, Docker) |
| Migrations | `make backend-migrate` |
| Backend tests | `make backend-test` |
| Frontend tests | `make frontend-test` |
| Type check (frontend) | `make frontend-typecheck` (tsc) |
| Python lint+format | `make ruff` |
| Type check (backend) | `make typecheck` (pyright) |
| Frontend lint | `make lint` |
| **Everything** | `make verify` (lint, type checks, and tests) |
| Regenerate TS event types | `make gen-events` (`make check-gen-events` = drift check, in CI and verify) |
| Regenerate golden stream fixtures | `make gen-fixtures` (drift-guarded by the seam suite) |
| Seed / reset dev data | `make seed` (one Topic + Study + synthetic deck) / `make reset-db` (drop+recreate DB, clear assets, migrate) |
| Seed a populated learner | `make seed-review` (7-item plan part-covered, several studies of varying age, one grounded, one untitled) — **use this before judging anything about space or emptiness**, since `make seed` leaves the product looking empty because it *is* empty |

After backend changes: `make ruff && make typecheck && make backend-test`. After frontend changes: `make frontend-typecheck && make lint && make frontend-test`.

## Architecture map

Two apps. Backend `backend/app/`, domain-first (spec §4.1):

- `core/` — config (pydantic-settings; **per-role model config**), database, exceptions, study event bus, logfire
- `agents/` — tutor/ composer/ planner/ illustrator/ + compactor.py + doctrine/ (tagged rules + compiled prompt projections; prompts are build artifacts with tests)
- `canvas/` — block schemas (discriminated union), the patch engine, validators, the §A6 SVG allowlist sanitizer. **`canvas/service.py` is the ONLY writer of `canvas_blocks`.**
- `illustration/` — the async SVG job runner + Illustrator executor (illustration-specific, no generic job framework)
- `studies/` — Study CRUD, the `StudyRestore` read model, the context-projection builder
- `runs/` — run loop, runs + run_events, the SSE endpoint, signal consumption
- `topics/` `plans/` `memory/` `sources/` — per spec §4.1

Frontend `frontend/src/`: `lib/stream/` (**the only SSE code in the app**), `features/study/` (canvas/, blocks/ — one renderer file per block type), `components/` shared (`AppShell` + `Sidebar` are the app frame around every route; `Composer` is the one input surface shared by Home and the study chat rail), `pages/` thin routes, `components/ui/` shadcn primitives only.

**The four governing rules (spec §3) — never violate:**
1. One voice: only the Tutor talks to the learner.
2. Models propose; application services validate and commit. Agents never touch DB sessions.
3. Streaming is a persistence protocol: every canvas change is a validated, versioned patch committed **before** its SSE event is emitted.
4. The model window is a projection rebuilt from Postgres each turn — never accumulated history.

## Where things go

- **New block type** → schema in `canvas/schemas.py` (union member) + renderer file in `features/study/blocks/` + registry entry + Composer guidance line. Schema test + renderer test.
- **New SSE event kind** → backend event union + `make gen-events` (never hand-edit TS event types) + reducer case + fixture.
- **New route** → domain `router.py` (HTTP only) → `service.py` (logic, returns schemas) → mounted in `main.py`. Mutating commands carry a client idempotency key (spec §4.6).
- **New setting** → `core/config.py` + `.env.example` in the same commit.
- **New agent behavior** → tools call services through `deps`; prompt text lives in `agents/*/`, doctrine-derived parts in `agents/doctrine/`.
- **New DB query** → explicit read-model query with a named owner; check the spec §4.2 index plan before adding an index.

## Conventions

- Routers = HTTP concerns only; services = business logic + direct `AsyncSession`; domain exceptions from `core/exceptions.py`, never raw HTTPException in services. No repository pattern.
- `get_db` auto-commits for plain HTTP routes only — the run loop owns its own short transactions (spec §4.5).
- **No per-row queries — an N+1 is a review-blocking defect.** No lazy ORM loads.
- **Pydantic AI DI:** agents are module-level stateless singletons; all per-run state (services, run_id, cancellation, event emitter) arrives via the deps dataclass through `RunContext`. Tools never import services directly.
- **Prompts & model surfaces:** every system prompt, tool docstring, tool return, and inter-agent message follows `docs/PROMPTING.md` (structure, one-owner rule, tool contract, typed briefs). Normative — violations are review-blocking.
- **Logging:** no `print()`, ever. Logfire spans/logs with `study_id`/`run_id`/`role` attributes where owned.
- **Dependencies:** uv-managed, locked. A new dependency requires a one-line justification in the commit body.
- **Migrations:** autogenerate → hand-review → never edit after commit; one head at all times. `alembic/versions/` excluded from ruff.
- Typing: full annotations; pyright must pass; `# type: ignore` requires a reason on the same line.
- Frontend: `@/` imports; **token-only colors** (the design tokens in `globals.css` are canonical; token names are frozen, values are governed by `docs/design/UX.md` — the normative design authority for all user-facing UI); CSS-first responsive, mobile-first utilities; no CSS files beyond `globals.css`; `rem` units, `dvh` for full-height.
- Module hygiene (soft): a module past ~400 lines or a component past ~80 lines of JSX should propose a split.
- **Language:** code, identifiers, comments, commits, docs, UI chrome — English. The content the agent teaches the learner — the learner's language. Never mix these up.
- Commits: conventional (`feat:`, `fix:`, `chore:`, …), no Co-Authored-By.

## Documentation standard

- A comment must state something the code cannot: an invariant, a constraint, a non-obvious why, or a spec reference (`# §4.3: commit-before-emit — do not reorder`). Never what the next line does.
- Deletion test: if removing the comment loses nothing, remove it.
- Banned: narration comments, banner comments, commented-out code, TODO without an issue number.
- Expected density: **most functions have zero comments.** A genuinely tricky one has one or two.
- Python docstrings: one imperative line, only where name + signature don't already say it. No Args/Returns/Raises sections when typing covers them.
- Frontend: types are the documentation; JSDoc only for non-obvious contracts.
- Comment slop is a **review-blocking defect** — same tier as an N+1.

## Testing standard

- Backend: pytest against **real Postgres** (fixtures in `conftest.py`) — SQLAlchemy is never mocked.
- **`pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` in conftest — tests never call a real LLM provider.** Agent behavior via `FunctionModel` (scripted turns + tool calls); `TestModel` for wiring checks only.
- Layers: schema constraint tests · service behavior tests (the bulk) · endpoint contract tests (httpx: status codes, idempotency, problem-details) · `tests/seam/` protocol suite with **golden stream fixtures shared with the frontend reducer tests**.
- Frontend: Vitest + RTL co-located; RTL queries only; MSW for HTTP. Priority: stream reducer fixtures → block renderer tests → interaction flows.
- Every work order pre-names the tests that define done. Every bug found later gets a regression test **before** its fix. Coverage is measured, never gated.

## Behavioral guidelines

**1. Think before coding.** State assumptions; if multiple interpretations exist, present them; if something is unclear or contradicts the spec, stop and ask — don't pick silently.

**2. Simplicity first.** Minimum code that solves the problem. No speculative features, abstractions for single-use code, or configurability nobody asked for. If 200 lines could be 50, rewrite.

**3. Surgical changes.** Touch only what the task requires. Don't improve adjacent code or reformat. Match existing style. Remove only orphans your own change created.

**4. Goal-driven execution.** Success criteria are the work order's DoD; run the commands, make them pass, report honestly — failures included.

## Maintenance contract

This file describes the **present**, never history. A change that alters commands, the architecture map, "where things go", or a convention updates this file **in the same commit** — that is part of the definition of done and gets checked in verification. Keep it lean: no changelog entries, no duplicated spec content.
