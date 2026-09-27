# Nebula

[![CI](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml/badge.svg)](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml)

**An AI tutor that teaches on a live canvas.** You talk to a tutor; it builds the lesson beside the conversation: explanations, worked examples, practice, tables and generated diagrams that persist, revise in place and are still there when you come back.

## What it does

- **Teaches, then adapts.** Tell it `1/2 + 1/3 = 2/5?` and it repairs that specific misconception, not the textbook definition. Practice stays unanswered until you try; feedback addresses the reasoning you submitted.
- **Keeps one coherent lesson.** Change a premise ("the yard is 10 m, not 8 m") or ask for a different drawing, and the existing blocks and SVG revise in place with the same identity instead of piling up contradictions.
- **Works across subjects.** Math, computing, chemistry, logic, economics and history were exercised with the same prompts. The prompts contain no subject recipes.
- **Plans when asked.** Turn a goal into an accepted syllabus, start lessons from it and track coverage. Optional PDF/PPTX sources ground a Study with page citations.

## How it works

```mermaid
flowchart LR
    UI[Chat + canvas] -->|HTTP commands| APP[Application services]
    APP --> T[Tutor]
    T -->|typed tool calls| C[Composer]
    T --> P[Planner]
    C --> I[Async Illustrator]
    C -->|bounded patches| APP
    P -->|typed plan| APP
    I -->|sanitized SVG or fallback| APP
    APP -->|commit state + events| DB[(Postgres)]
    DB -->|ordered replay| SSE[SSE]
    SSE --> UI
```

One model owns the conversation. The **Tutor** talks to the learner and delegates through typed tools. The **Composer** authors canvas blocks, the **Illustrator** draws SVG asynchronously and the **Planner** returns a syllabus. Specialists get self-contained briefs, never the transcript, and never speak to the learner.

The engineering decisions that matter:

- **Models propose; services commit.** Agents never hold a database session. A single patch service validates ownership, payload schemas, expected versions and per-turn limits, then commits. Every canvas change is versioned in Postgres *before* it streams, so reconnects replay an ordered event log instead of trusting streamed tokens.
- **The context window is a projection, rebuilt every turn** from durable state: topic goal, plan constraints, scoped learner memory, a canvas digest, a structured summary and recent turns. Compaction summarizes history without deleting the visible transcript.
- **Revisions are a protocol, not a prompt.** `revise_canvas` is preview-then-commit: the first call returns the selected blocks and their neighbors without mutating anything, and the second commits an id-preserving rewrite. The learner's own message goes verbatim to the Composer as the objective. This came out of eval traces: the Tutor was inventing near-miss block UUIDs, getting rejected, then narrowing the edit and appending contradicting sections. On small canvases the tool schema now offers the exact live block ids as an enum. Afterwards, six real multi-turn journeys produced **zero invalid ids**.
- **Visuals have failure paths.** Generated SVG passes an allowlist sanitizer on the server and again in the browser. A failed illustration shows a fallback instead of silently disappearing. Safety is enforced in code, and drawing faithfulness is judged separately in review.
- **Local-first on purpose.** One backend worker, in-process execution and Postgres as the only moving part: no queue, vector store or agent framework to operate. Scaling out would mean changing those boundaries, and that is a deliberate tradeoff.

Start reading at [the patch service](backend/app/canvas/service.py), [the Tutor's tools](backend/app/agents/tutor/agent.py) and [the SVG sanitizer](backend/app/canvas/sanitizer.py). Their contracts are in the [stream/recovery](backend/tests/seam/test_stream_protocol.py), [revision](backend/tests/test_revise_path.py) and [adversarial SVG](backend/tests/test_svg_sanitizer.py) tests.

## Evaluation

Deterministic CI proves contracts: real-Postgres backend tests, frontend interaction tests, generated stream types, lint, types and a production build. CI cannot show whether it teaches well, so that was measured separately with real models, under a hard budget:

| Stage | What ran | Result |
| --- | --- | --- |
| Short cases | 12 development + 6 held-out conversations across six subject families ([Pydantic Evals dataset](backend/evals/teaching_cases.json)) | Baseline 9/12 → 12/12 development and 6/6 held out after one general refinement |
| Long journeys | Operator-played multi-turn sessions (5–9 learner moves each) with real wrong answers, premise changes, visual revisions, reloads and continuation | Used for diagnosis: traced failures to tool-level causes (above) instead of adding prompt rules |
| Reserved final set | Three new journeys (geometry, chemistry, conditional logic), briefs and rubric frozen before the candidate existed, opened only after freezing it | Independent review against the rubric: **0 major defects, all three ready to demonstrate** |

All requests go through the application's real services and a disposable database, with SDK retries off, no provider fallback and no paid judge. A shared ledger reserves a conservative cost before every request and never resets: 1,329 requests in total, **US$3.69 accounted against a US$4.50 ceiling**, including the reserve kept for one request whose charge is unknown. The usage-priced estimate is about US$0.67. Median turn time across the closure runs was 27 s, including specialist and illustration work. Learner-visible transcripts, block payloads, the independent review and costs are in [final-validation-2026-09-27.json](backend/evals/artifacts/final-validation-2026-09-27.json); earlier stages are in [real-teaching-2026-09-26.json](backend/evals/artifacts/real-teaching-2026-09-26.json), and setup, migration, browser and dependency checks in the [verification record](docs/assets/verification.json). Failures are kept alongside the passing runs.

Known limits, stated plainly:

- **Implicit premises can be dropped.** In the hardest economics case (a partly refundable ticket), a revision kept the correct forward cost but lost the implicit original payment and its sunk share.
- **Revision polish.** A revision can leave one stale heading or callout for a turn, and revised misconception blocks sometimes paraphrase a claim the learner never made.
- **Drawings are occasionally wrong.** A generated diagram can have a geometry error (one malformed pie sector across the runs). It was redrawn correctly once the learner pointed it out.
- **Operator-played journeys are bounded evidence** about behavior. They do not prove that people learn.

## Run it locally

Requires Python 3.12, Node 20+, [uv](https://docs.astral.sh/uv/) and Docker. From the repository root:

```bash
cp backend/.env.example backend/.env
make backend-up
(cd backend && uv sync --all-groups --locked) && (cd frontend && npm ci)
make backend-migrate && make seed
FAKE_MODEL=1 make bdev   # backend on :8031, scripted model: no API key, no cost
make fdev                # open http://localhost:5173
```

`FAKE_MODEL=1` runs the real application with scripted model responses, which is enough to explore the interface (`make seed-review` adds a populated learner). For real teaching, add an OpenAI key to `backend/.env` and drop `FAKE_MODEL`. Calls cost money. The app has ownership-scoped services but **no authentication**, so keep it on localhost. Set `LOGFIRE_TOKEN` to export lifecycle, agent and tool traces to a private Logfire project. Content and SQL spans are opt-in.

```bash
FAKE_MODEL=1 make verify && (cd frontend && npm run build)   # the CI checks
```

## Stack

FastAPI · Pydantic AI · PostgreSQL · SQLAlchemy/Alembic · React 19 · Vite · TypeScript · Tailwind · KaTeX · Logfire. Backend code is domain-first under `backend/app/` (`agents/`, `canvas/`, `runs/`, `studies/`, …); the frontend has one SSE client and one renderer per block type.

## Documentation

- [Product and architecture specification](docs/NEBULA_V2_SPEC.md): behavior, persistence, streaming protocol, model roster and release criteria.
- [UX](docs/UX.md): experience rules and browser QA.
- [Prompting standard](docs/PROMPTING.md): how model-facing instructions are owned. The prompts themselves live in code.
- [Repository instructions](AGENTS.md): conventions for humans and coding agents.

## License

[MIT](LICENSE).
