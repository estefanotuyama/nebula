# Nebula repository instructions

Nebula is a conversational learning product: the Tutor teaches on a live canvas beside chat. The backend is FastAPI, Pydantic AI, and Postgres; the frontend is React 19, Vite, and TypeScript.

## Authority

1. The current work order and `docs/ARCHITECTURE.md` own product behavior, system invariants and runtime contracts.
2. This file owns repository work, comments, docstrings, test interpretation, and verification.
3. The model-facing surfaces section of `docs/ARCHITECTURE.md` owns the standard for system prompts, tool docstrings and schemas, tool returns, and inter-agent briefs. System prompt literals stay in `backend/app/agents/<role>/prompts.py`; tool docstrings stay beside their tools.
4. The design system and UX section of `docs/ARCHITECTURE.md` owns visual rules, motion and experience invariants.
5. Code, tests, Make targets, CI, and configuration show what the checkout currently enforces. They do not silently redefine product intent.

On conflict, follow the higher authority and report the conflict rather than improvising. Git history preserves retired plans and audits; they are not active instructions.

## Simplicity and scope

Choose the simplest approach that fully accomplishes the task. Add indirection, abstraction, configuration, or dependencies only for a concrete present requirement. Touch only required lines, match existing style, and remove only orphans created by the change. Do not refactor adjacent code.

State assumptions and material tradeoffs before coding. If the request or spec is genuinely ambiguous, stop and ask. Define success with observable behavior and named verification, then run it and report failures honestly.

## Commands

| Task | Command |
| --- | --- |
| Backend dev | `make bdev` |
| Frontend dev | `make fdev` |
| Database | `make backend-up` |
| Migrations | `make backend-migrate` |
| Backend tests | `make backend-test` |
| Frontend tests | `make frontend-test` |
| Frontend type check | `make frontend-typecheck` |
| Python lint and format check | `make ruff` |
| Backend type check | `make typecheck` |
| Frontend lint | `make lint` |
| Full verification | `make verify` |
| Agent instruction compatibility | `make check-agent-instructions` |
| Regenerate TS event types | `make gen-events` (`make check-gen-events` checks drift) |
| Regenerate stream fixtures | `make gen-fixtures` |
| Seed or reset dev data | `make seed` / `make reset-db` |
| Seed a populated learner | `make seed-review` |

Use `make seed-review` before judging space or empty states. After backend changes, run `make ruff`, `make typecheck`, and `make backend-test`. After frontend changes, run `make frontend-typecheck`, `make lint`, and `make frontend-test`.

## Architecture

The backend lives in `backend/app/` and is domain-first:

- `core/`: configuration, database, exceptions, event bus, and Logfire.
- `agents/`: Tutor, Composer, Planner, Illustrator, Compactor, and doctrine.
- `canvas/`: block schemas, patch engine, validators, and SVG sanitizer. `canvas/service.py` is the only writer of `canvas_blocks`.
- `illustration/`: the illustration-specific async job runner.
- `studies/`: Study CRUD, restore model, and context projection.
- `runs/`: run loop, persisted events, SSE, and signal consumption.
- `topics/`, `plans/`, `memory/`, and `sources/`: their named domains.

The frontend lives in `frontend/src/`:

- `lib/stream/` is the only SSE implementation.
- `features/study/` owns the canvas and one renderer per block type.
- `components/` owns shared UI; `AppShell` and `Sidebar` frame every route, and `Composer` is the shared input.
- `pages/` contains thin routes; `components/ui/` contains shadcn primitives only.

Never violate the governing runtime rules:

1. Only the Tutor owns the learner conversation. Composer-authored canvas prose may address the learner,
   but specialists never send chat responses.
2. Models propose; application services validate and commit. Agents never receive database sessions.
3. Every canvas change is validated, versioned, committed, then emitted over SSE.
4. The model window is rebuilt from Postgres each turn, never accumulated history.

## Placement

- New block type: add the backend union member, a renderer file and registry entry, Composer guidance, and schema and renderer tests.
- New SSE event: update the backend event union, run `make gen-events`, add the reducer case and fixture, and never hand-edit generated types.
- New route: domain `router.py` for HTTP, `service.py` for logic and schemas, then mount in `main.py`. Mutations carry a client idempotency key.
- New setting: update `core/config.py` and `.env.example` together.
- New agent behavior: tools call services through `deps`; prompt literals stay under `agents/<role>/`, and doctrine-derived content stays in `agents/doctrine/`.
- New database query: use an explicit read model with a named owner; tie any new index to a named query, as in the `docs/ARCHITECTURE.md` persistence section.

## Runtime conventions

- Routers handle HTTP only. Services hold business logic and direct `AsyncSession` use. Services raise domain exceptions, not `HTTPException`. Do not add a repository layer.
- `get_db` auto-commits only plain HTTP routes. The run loop owns short transactions.
- Per-row queries and lazy ORM loads are forbidden; an N+1 is review-blocking.
- Agents are stateless module-level singletons. Per-run services, ids, cancellation, and event emission arrive through the Pydantic AI deps dataclass and `RunContext`. Tools do not import services directly.
- Follow the model-facing surfaces section of `docs/ARCHITECTURE.md` for system prompts, tool descriptions and schemas, tool returns, and inter-agent messages.
- Use Logfire, never `print()`. Attach `study_id`, `run_id`, and `role` where owned.
- Dependencies are uv-managed and locked. Justify a new dependency in the commit body.
- Autogenerate and hand-review migrations; never edit a committed migration. Keep one head.
- Use full Python annotations. Every `# type: ignore` includes an inline reason.
- Frontend code uses `@/` imports, design tokens, CSS-first mobile-first responsiveness, `rem`, and `dvh`. Add no CSS file beyond `globals.css`.
- Code, identifiers, comments, commits, docs, and UI chrome are English. Teaching content uses the learner's language.
- Use conventional commits and no co-author trailer.

## Comments and docstrings

Default to no comment or docstring. Keep prose only for a non-obvious invariant, security or ownership boundary, framework limitation, performance tradeoff, or concise rationale that code and types cannot express.

Delete narration, dated history, hypotheses, risk registers, obsolete measurements, dead references, commented-out code, and TODOs without a tracked issue. Ordinary Python docstrings are optional when typed names and signatures suffice; otherwise state the shortest complete caller contract without repeating typed Args, Returns, or Raises. TypeScript types are the default documentation; use JSDoc only for a non-obvious consumer contract.

Pydantic AI tool docstrings and model-visible field descriptions are prompt contracts governed by the model-facing surfaces section of `docs/ARCHITECTURE.md`. They may be structured and multiline.

## Testing and proof

Every test names the contract it proves. Prefer public behavior and typed boundaries over wording, DOM ancestry, CSS classes, or vendor markup. Add a regression test before fixing a reported bug. Coverage is measured, not gated.

- Backend tests use real Postgres; SQLAlchemy is not mocked. They prove service, constraint, and transaction behavior. The current metadata fixture does not prove Alembic migration correctness. Test configuration disables real model requests.
- `FunctionModel` proves a scripted trajectory or provider-visible tool surface. It does not prove production-model judgment. `TestModel` is optional for concrete wiring checks.
- Prompt tests may prove sections, ordering, static-prefix rules, tool exposure, schemas, doctrine tags, and one-owner structure. They do not prove that a production model follows prose.
- Shared SSE fixtures are protocol examples. They do not prove that the live backend serializer emitted those bytes.
- RTL and MSW prove accessible interaction and HTTP wiring. They do not prove geometry.
- Manual browser QA, below, is the current visual merge check for UI changes. Green CI is not visual proof.
- Approved real-provider evals measure named behaviors and quality dimensions over failure-seeded and clearly labeled authored coverage cases with explicit rubrics. They do not replace deterministic application contracts, require explicit spend approval, and stay outside deterministic CI; `backend/evals/` owns the cases and recorded results.

A removed test must map to an equal or stronger deterministic contract, a named deferred behavioral eval, or an explicit obsolete reason.

### Browser QA

Before merging a UI change, run the app with `FAKE_MODEL=1` (`make seed-review` for populated states) and check every surface the change touches:

- Widths 800, 1024 and 1440: no horizontal overflow, clipped controls or prose squeezed into a narrow column; the chat rail and canvas keep their floors.
- Keyboard: every control is reachable with a visible focus ring; row actions and gutter pins answer Left/Right; overlays trap focus, close on Esc and return focus to their opener; the splitter moves on Left/Right/Home/End.
- Reduced motion: every animation is instant, route morphs are skipped, and nothing is missing at rest.
- States: loading, empty, error and failed states render as the design section describes; restored content renders at rest, and reload restores the same place.
- The browser console shows no errors or React warnings.

## Maintenance

Keep this file present-tense and lean. A change to commands, architecture, placement, or conventions updates it in the same commit, and a change to a documented runtime contract updates `docs/ARCHITECTURE.md`. Do not add changelog entries, inventories, evidence tables, or text duplicated from `docs/ARCHITECTURE.md`.
