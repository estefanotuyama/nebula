# Nebula

[![CI](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml/badge.svg)](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml)

Nebula is a conversational learning product. You talk to a tutor agent, and it teaches you on a live content canvas that sits beside the chat: it writes explanations, draws diagrams, plots functions, and drops in quizzes as the lesson unfolds. There are no forms and no wizard flows. The agent decides what to teach and how to show it, the way a good tutor would.

It is a portfolio project built to prove one pattern is repeatable: a conversational agent driving a live, durable canvas over streaming. Learning is the domain; the harder story is the engineering underneath it.

## Demo

_A demo GIF and video are pending (a stop-condition item, produced from real study sessions)._

<!-- ![Nebula demo](docs/demo.gif) -->

## Status

Nebula v2 is a local-first beta, built and running end to end without any real model calls yet.

- **Local and single-user.** No public deploy, no auth, no billing. Those are explicitly out of scope for v2.
- **Provider-free build.** Every phase was built and tested with a fake-model harness (`FAKE_MODEL=1`). Tests never call a real LLM provider. The real-provider runs (latency numbers, model feel-checks) are batched into human-present checkpoints, one of which is still ahead.
- **What is not done yet.** The eval harness is deferred by design (seeded from real failures, built pre-ship). The demo video and case study are pending. The stop condition and remaining work live in the spec (section 7.4).

This is v2, a ground-up rebirth of an earlier slides-to-study app. The v1 code is preserved on the `v1` branch and tag `v1-final`.

## What it demonstrates

- **Streaming as a persistence protocol.** Every canvas change is a validated, versioned patch committed to Postgres *before* its SSE event is emitted. The client applies patches by contiguous sequence and reconciles from a snapshot on any gap. Commit-before-emit is the shape of the code, not a discipline.
- **A crash matrix that actually recovers.** Each failure stage (before the transaction, mid-transaction, after commit but before the wake, after the wake but before the send, and a client-side reducer error) has a defined recovery and a test that proves it. A blunt full-restore endpoint is always correct by construction.
- **One writer, typed contracts.** Agents propose; application services validate and commit. `canvas/service.py` is the only writer of canvas state. Agents never touch a database session.
- **A rebuilt-each-turn model window.** The context sent to the model is a projection assembled from Postgres every turn, never an accumulation of raw history. Long conversations auto-compact into a structured summary while the full transcript stays intact.
- **19 block types** with one renderer per type, including server-sampled function charts (no expression evaluation in the browser) and agent-authored SVG illustrations behind an allowlist sanitizer plus a browser-side re-sanitization pass.

The single source of truth for what the product is and why each decision was made is the spec:

**[NEBULA_V2_SPEC.md](NEBULA_V2_SPEC.md)** is the deep dive. It carries the interaction model, the agent architecture, the backend and frontend specs, the data model with its integrity rules, and the cost and observability story.

## Architecture

```mermaid
flowchart LR
    subgraph Client["React 19 + Vite + TS"]
        UI["Study view: chat rail + live canvas"]
        RED["Single stream reducer per study"]
    end
    subgraph Server["FastAPI + Pydantic AI"]
        API["Routers -> services"]
        AG["Agents: Tutor / Composer / Planner / Illustrator"]
        RUN["Run loop + SSE stream"]
    end
    DB[("PostgreSQL 16")]

    UI -- "commands (HTTP)" --> API
    RED <-- "one SSE stream/study" --> RUN
    API --> AG
    AG -- "validated patches" --> API
    API --> DB
    RUN --> DB
```

The four governing rules (spec section 3), enforced throughout: one voice (only the Tutor talks to the learner); models propose while services validate and commit; streaming is a persistence protocol (commit before emit); and the model window is a projection rebuilt from Postgres each turn.

The backend is domain-first (`agents/`, `canvas/`, `runs/`, `studies/`, `topics/`, `plans/`, `memory/`, `sources/`). The frontend keeps all SSE code in one place (`lib/stream/`) and one block renderer per file.

## Setup

Prerequisites: Python 3.12+, Node 20+, Docker (for Postgres), and [uv](https://docs.astral.sh/uv/).

```bash
make backend-up                         # 1. Postgres 16 in Docker
cp backend/.env.example backend/.env    # 2. config (placeholder keys are fine for fake-model mode)
make backend-migrate                    # 3. install backend deps (uv) and run migrations
(cd frontend && npm install)            # 4. install frontend deps
make seed                               # 5. a Topic, a Study, and a synthetic sample deck
```

Then run the two apps in separate terminals:

```bash
FAKE_MODEL=1 make bdev   # FastAPI on :8031, scripted agents, no provider keys needed
make fdev                # Vite on :5173
```

Open http://localhost:5173 and start a study. `FAKE_MODEL=1` runs the real streaming pipeline against scripted agents, so you can exercise the whole product offline. Real model calls only happen when you supply provider keys in `backend/.env` and drop `FAKE_MODEL`.

`make reset-db` drops and recreates the database, clears the assets directory, and re-migrates when you want a clean slate.

## Development

| Task | Command |
| --- | --- |
| Everything (lint, type checks, tests) | `make verify` |
| Backend tests (real Postgres) | `make backend-test` |
| Frontend tests | `make frontend-test` |
| Latency harness (not CI) | `FAKE_MODEL=1 uv run python scripts/latency_harness.py` (from `backend/`) |
| Cost report vs the budget line | `uv run python scripts/cost_report.py` (from `backend/`) |

Tests run against a real Postgres database, and `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` is set so the suite can never reach a real provider. Agent behavior is tested with scripted models; the shared golden stream fixtures are consumed by both the backend seam tests and the frontend reducer tests, so the two halves of the protocol cannot drift.

## License

MIT. See [LICENSE](LICENSE).
