# Phase 0 — Scaffold & repo mechanics

**Goal:** an empty-but-real v2 monorepo: both apps boot, all check commands run green, CI passes, and every later phase has a home.
**Normative spec sections:** §4.1 (layout), §4.8 (config & testing), §6.1 (model config, pydantic-ai pin), §6.4 (Logfire).
**Precondition (driver, already done):** v1 preserved on branch `v1` + tag `v1-final`; root `CLAUDE.md` (v2) and `AGENTS.md` installed.

## Deliverables

- Remove v1 application code from master (`frontend/`, `backend/`, v1 Makefile targets). Keep: `NEBULA_V2_SPEC.md`, `docs/`, `CLAUDE.md`, `AGENTS.md`, `.claude/`, `.gitignore` (updated).
- `backend/` — uv-managed (`pyproject.toml` + lockfile): FastAPI app with the §4.1 package skeleton (`core/ agents/ canvas/ studies/ runs/ topics/ plans/ memory/ sources/` — empty `__init__.py` + placeholder modules only where wiring demands), health route, `core/config.py` (pydantic-settings; provider keys; **per-role model config** `role → {model, settings, fallback}` per §6.1, env-overridable), `core/database.py` (async engine + `get_db`), `core/exceptions.py` (v1's domain-exception pattern), `core/logfire.py` (env-gated init: no-op without a token; dev/prod environments per §6.4).
- Dependencies pinned: `pydantic-ai==2.13.*`, fastapi, uvicorn, sqlalchemy[asyncio], asyncpg, alembic, pydantic-settings, logfire; dev: pytest, pytest-asyncio, httpx, ruff, pyright.
- Alembic initialized (env wired to settings; no tables yet).
- `docker-compose.yml`: Postgres 16 (dev DB + test DB).
- `backend/tests/conftest.py`: real-Postgres `db_session`/`client` fixtures (v1 pattern) + `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`. One trivial DB round-trip test + one config test.
- `frontend/` — Vite + React 19 + TS strict + Tailwind v4 + shadcn/ui init, `@/` alias, TanStack Query installed, **v1's `globals.css` design tokens ported verbatim from the `v1` branch** (`git show v1:frontend/src/globals.css` or equivalent path), ESLint + Prettier, Vitest + RTL with one trivial render test.
- Root `Makefile`: `bdev fdev backend-up backend-migrate backend-test frontend-test lint ruff typecheck verify` (`verify` = ruff + typecheck + backend-test + lint + frontend-test).
- `.github/workflows/ci.yml`: backend job (ruff, pyright, pytest with Postgres service), frontend job (lint, tsc, vitest). Runs on push.
- `.env.example` covering every setting in `core/config.py`.

## Out of scope

- Any database table or migration content (phase 1). Any agent code (phase 5). Any real UI beyond the Vite starter cleaned to a blank shell. No block schemas, no SSE, no routes beyond health.

## Definition of done

- [ ] `make verify` green locally.
- [ ] `make bdev` serves health; `make fdev` serves the blank shell.
- [ ] `make backend-up && make backend-migrate` runs clean (empty migration state is fine).
- [ ] CI workflow file present and self-consistent (driver confirms green after push).
- [ ] `.env.example` matches `core/config.py` exactly.
- [ ] The app boots and this whole DoD passes with **placeholder** provider keys — nothing validates key realness at import time (the build runs provider-free; see BUILD_PLAN's checkpoints).

## Verification (phase-specific)

- Per-role model config matches §6.1's table (ids, settings, fallbacks) — read it line by line.
- `ALLOW_MODEL_REQUESTS = False` present in conftest.
- v1 tokens actually match the `v1` branch file (diff them).
- CLAUDE.md commands table tells the truth against the Makefile.
