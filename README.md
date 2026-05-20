# Nebula

Nebula turns lecture slides (PDF / PPTX) — or a free-form topic prompt — into an interactive study experience: structured text, callouts, diagrams, code walks, quizzes, predict-and-reveal exercises, and runnable sliders, all grounded in the source material and streamed to the browser as they're generated. A second model powers an in-study tutor that you can ask questions, scoped to the block you're reading.

> [!NOTE]
> Nebula is built as an applied-AI portfolio artifact, not a SaaS. See [PLAN.md](PLAN.md) for the milestones and explicit stop condition.

## Screenshots

| Library | Study view | Learn Anything intake |
| --- | --- | --- |
| ![Library](docs/screenshots/library.png) | ![Study view](docs/screenshots/study.png) | ![Learn intake](docs/screenshots/learn-intake.png) |

> _Screenshots are placeholders for now — the PNG paths above are expected under `docs/screenshots/`._

## Architecture

```mermaid
flowchart LR
    subgraph Client["Browser (React 19 + Vite + Tailwind v4)"]
        UI[SPA]
    end

    subgraph Server["FastAPI backend"]
        API[REST + SSE endpoints]
        Gen[Generation pipeline<br/>planner → preamble → parallel sections]
        Chat[Chat / tutor service]
    end

    DB[(PostgreSQL 16<br/>folders, studies, blocks JSONB)]
    Gemini[Gemini 2.5 Flash<br/>structured outputs]
    OpenAI[OpenAI gpt-4o-mini<br/>chat + learn intake]

    UI -- HTTP --> API
    UI <-- SSE --> API
    API <--> DB
    Gen --> Gemini
    Chat --> OpenAI
    API --> Gen
    API --> Chat
```

Domain-first backend layout: `folders/`, `studies/`, `generation/`, `chat/`, `learn/` each own their own `router.py` / `service.py` / `schemas.py` / `models.py`. Shared infra (`core/`) holds DB session, config, exceptions, and the retry/backoff wrapper around LLM calls.

## Hard problems solved

This README will grow as later milestones land. For now:

- **Learning-science-grounded generation.** [`backend/app/generation/prompts.py`](backend/app/generation/prompts.py) (1,000+ lines) encodes Sweller (Cognitive Load), Paivio (Dual Coding), Chi (ICAP), and Bjork (Desirable Difficulties), with BAD/GOOD examples for every elaboration technique — not a token-stuffed mega-prompt.
- **Streaming + retry surface.** [`backend/app/core/llm_retry.py`](backend/app/core/llm_retry.py) wraps LLM calls with exponential backoff, fallback JSON parsing, and OTel spans. SSE endpoints stream both generation progress and chat tokens.
- **AI trust model.** LLM outputs are treated as data, not code — see the "Limitations & known issues" section below. Eval harness and `SECURITY.md` are scoped for [PLAN.md](PLAN.md) milestones M2 and M3.

## Setup

Prerequisites: Node 20+, Python 3.13+, Docker (for Postgres), `uv` for Python dependency management.

1. **Install dependencies:**
   ```bash
   make install          # frontend
   make backend-install  # backend
   ```
2. **Configure environment.**
   - Backend: copy `backend/.env.example` → `backend/.env` and fill in `GEMINI_API_KEY`, `OPENAI_API_KEY`, and the database URL.
   - Frontend: copy `frontend/.env.example` → `frontend/.env` (only `VITE_API_URL` is required).
3. **Start PostgreSQL and run migrations:**
   ```bash
   make backend-up
   make backend-migrate
   ```
4. **Run the apps (in two terminals):**
   ```bash
   make bdev   # FastAPI on :8031
   make fdev   # Vite on  :5173
   ```
5. **(Optional) Seed sample folders and studies for development:**
   ```bash
   make backend-seed
   ```

Tests and linters:

| Task               | Command              |
| ------------------ | -------------------- |
| Frontend lint      | `make lint`          |
| Frontend tests     | `make frontend-test` |
| Backend tests      | `make backend-test`  |
| Python format/lint | `make ruff`          |

## Limitations & known issues

- **LLM outputs are treated as data, not code.** The `slider_chart` interactive widget runs model-supplied math expressions through a hand-written safe evaluator ([`frontend/src/lib/safe-expr.ts`](frontend/src/lib/safe-expr.ts)) that only accepts numeric literals, scope variables, `+ - * / ^`, parentheses, and a fixed function whitelist. Pattern matching in the `input_output` widget goes through a length-capped, nested-quantifier-rejecting wrapper ([`frontend/src/lib/safe-regex.ts`](frontend/src/lib/safe-regex.ts)).
- **No eval harness yet.** Generation quality has not been measured against fixtures; that work is scoped for Milestone 2 ([PLAN.md](PLAN.md)).
- **No threat model document yet.** A full `SECURITY.md` covering prompt-injection, source-faithfulness, and academic-integrity surfaces is scoped for Milestone 3.
- **Mobile is minimum-viable.** Below the `md:` breakpoint the sidebar collapses to a drawer; complex blocks (diagrams, slider charts) are usable but not polished.
- **No auth, no sharing, no billing.** Single-user developer setup only.
- **No virus scanning on uploads.** Uploaded files are assumed to be trusted source material.

## Project status

Nebula is in the middle of a four-milestone "career-artifact finishing" plan — see [PLAN.md](PLAN.md) for the locked roadmap and stop condition.
