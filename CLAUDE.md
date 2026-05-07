# Nebula project specific guidelines

Web app that transforms lecture slides (.pptx, .pdf) into interactive, AI-generated study content. SPA frontend consuming a FastAPI backend — no SSR, no Next.js.

## Commands

| Task               | Command                                               |
| ------------------ | ----------------------------------------------------- |
| Frontend dev       | `make fdev` (Vite on :5173)                           |
| Backend dev        | `make bdev` (uvicorn on :8031)                        |
| Start database     | `make backend-up` (PostgreSQL 16 via Docker on :5432) |
| Migrations         | `make backend-migrate`                                |
| Backend tests      | `make backend-test`                                   |
| Frontend lint      | `make lint`                                           |
| Frontend tests     | `make frontend-test` (Vitest)                         |
| Python format/lint | `make ruff` (ruff check --fix + ruff format)          |
| Install all deps   | `make install && make backend-install`                |

After any backend change: `make ruff` then `make backend-test`. After any frontend change: `make lint` then `make frontend-test`.

## Architecture

Monorepo with two apps:

- `frontend/` — React 19 + Vite 8 + TypeScript + Tailwind v4 + shadcn/ui. Path alias `@/` → `src/`.
- `backend/` — FastAPI + SQLAlchemy 2.0 async + PostgreSQL 16. Domain-first layout: each domain is a self-contained package (`folders/`, `studies/`, `generation/`, `chat/`) with its own `router.py`, `schemas.py`, `models.py` (where needed), `service.py`. Shared infrastructure lives in `core/` only.

Key data model: **Folder** (hierarchical, `parent_id` self-ref) → **Study** (generated content from one upload, `blocks` stored as JSONB).

Backend exposes two SSE endpoints: `GET /studies/{id}/stream` for generation progress and `POST /studies/{id}/chat` for AI chat streaming — no Celery/Redis in V0.

AI services: **Gemini** (google-genai, `GEMINI_API_KEY`) powers study generation. **OpenAI** (`OPENAI_API_KEY`, default model `gpt-4o-mini`) powers the chat feature. Both are configured via `app.core.config`.

## Conventions

**Frontend**

- All imports use `@/` alias (`@/components/ui/button`, `@/lib/utils`)
- Semantic colors (green/amber/red/cyan) only in callouts, badges, and status indicators.
- Border-radius: `8px` for inputs/small cards, `10-12px` for large cards/panels. Smaller inline elements (badges, toggles) may use `4-6px`.
- UI language is English.
- Component organization:
  - `src/components/ui/` — shadcn/ui primitives only (button, input, dialog, etc.). No app logic.
  - `src/components/` — shared app-level components used across multiple pages (sidebar, breadcrumb, file-upload, etc.).
  - `src/pages/` — one file per route. Thin orchestrators that compose components and hooks — minimal logic.
  - `src/features/<domain>/` — domain-specific components grouped by feature (e.g., `features/study/blocks/`, `features/study/chat/`, `features/library/`). Mirrors the backend's domain-first layout.
  - `src/hooks/` — shared custom hooks. Feature-specific hooks live inside their feature folder.
  - `src/lib/` — pure utilities, API client, constants.
- Extract a component when it has its own state, is reused, or exceeds ~80 lines of JSX. Each study block renderer (e.g., `TextBlock`, `CalloutBlock`, `DiagramBlock`) gets its own file under `features/study/blocks/`.
- CSS & Responsiveness:
  - **CSS-first**: all responsive behavior that is purely visual (show/hide, reflow, spacing) must be done with Tailwind classes — never JS. Use `hidden md:block`, `flex-col md:flex-row`, etc.
  - **Mobile-first**: the unsuffixed Tailwind classes are the mobile base. Add complexity upward with `sm:`, `md:`, `lg:`. Never write desktop-first and override down.
  - **Container queries**: use Tailwind v4 `@container` utilities when a component's layout should adapt to its parent's width, not the viewport (e.g., study blocks or cards reused in different layout zones).
  - **JS for structural changes only**: use a `useMediaQuery` hook only when the DOM tree itself must differ between breakpoints (e.g., `<MobileDrawer>` vs `<DesktopSidebar>`). Hiding via `display: none` still downloads and renders the component — prefer conditional rendering when the hidden tree is heavy.
  - **Units**: use `rem` for typography and spacing. Use `dvh` (dynamic viewport height) instead of `vh` for full-screen layouts — this avoids the mobile address-bar overlap issue. Avoid fixed `px` except for borders and fine details.
  - **Media**: images and videos must be fluid by default (`max-w-full h-auto`).
  - **No separate CSS files**: all styles live in Tailwind classes in JSX. No CSS Modules, no CSS-in-JS, no global stylesheets beyond `globals.css` (Tailwind base/reset).
- Colors & theming:
  - **Token-only colors in JSX**: every color must reference a Tailwind token — never use raw `rgba()`, `#hex`, or `var(--*)` in arbitrary brackets.
  - **Default theme**: define CSS vars in `:root` in `globals.css`.
  - **Additional themes**: define vars under a class selector (e.g., `.light`) — enables Tailwind's `@custom-variant` to work with class-prefixed utilities.
  - **Single source of truth**: all color values live in `globals.css`. Tailwind tokens wired via `@theme inline`.
  - **Adding a new theme**: define CSS vars under a class selector, add `@custom-variant` for Tailwind v4 compatibility.

**Backend**

- Domain layer responsibilities: `router.py` handles HTTP concerns (status codes, request parsing) and delegates to the service — no business logic. `service.py` contains all business logic, DB queries, and returns Pydantic response schemas. `schemas.py` defines request/response models. `models.py` defines SQLAlchemy ORM models.
- Cross-module SQLAlchemy model imports use `TYPE_CHECKING` guard to avoid circular imports (see `folders/models.py` and `studies/models.py`).
- `alembic/versions/` is excluded from ruff — never hand-edit migration files.
- Raise domain exceptions from `app.core.exceptions` — never generic HTTP exceptions directly in services. Existing types: `NotFoundError`, `BadRequestError`, `FileTooLargeError`, `UnsupportedFileTypeError`, `GenerationError`. Add new types there if needed and wire a handler in `main.py`.
- Services access the DB directly via SQLAlchemy `AsyncSession` — no repository pattern.
- `get_db` dependency (from `app.core.database`) auto-commits on success and auto-rollbacks on exception — don't add manual commit/rollback in services.
- Config via pydantic-settings: env vars loaded from `.env`, accessed via `settings` singleton from `app.core.config`. Never hardcode config values.
- Each domain's `router` is mounted in `app/main.py` with its own prefix. New domains must be wired there.
- Generated content language is user-configurable.
- Chat responses are streamed via SSE (`event: token` / `event: done` / `event: error`). The chat service takes a `block_id` to optionally focus the AI on a specific block — this is injected as a `BLOCK_FOCUS_ADDENDUM` into the system prompt.

**Testing**

- Write tests after every new feature, before committing.
- Backend: `backend/tests/`. Use `db_session`/`client` fixtures from `conftest.py` — tests hit a real PostgreSQL test DB, never mock SQLAlchemy. Run with `make backend-test`.
- Frontend: Vitest + React Testing Library. Test files co-located as `component-name.test.tsx` next to source. Use RTL queries (`getByRole`, `getByText`) — never querySelector or implementation details. Run with `make frontend-test`.

**Git**

- Conventional commits (`feat:`, `fix:`, `chore:`, etc.).
- One branch per issue (`feature/issue-N-short-description`).

## Self-improvement

After a coding session, if a repeated mistake or a validated pattern revealed a missing convention, propose adding it to this file. Only add what would actually prevent future errors — not obvious things.

# Behavioral guidelines

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## Agent skills

### Issue tracker

Issues live in the `estefanotuyama/nebula` GitHub repository, managed via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical labels — `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — one `CONTEXT.md` at the repo root, ADRs under `docs/adr/`. See `docs/agents/domain.md`.
