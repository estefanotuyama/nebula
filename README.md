# Nebula

[![CI](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml/badge.svg)](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml)

**An AI tutor that teaches on a live canvas.** You talk to a tutor; it builds the lesson beside the conversation: explanations, worked examples, practice, tables and generated diagrams that persist and revise in place.

![Nebula in a minute: a question becomes a lesson, a drawing of the learner's example, a quiz with feedback, a study plan for an exam, and a lesson from a PDF with page citations](docs/assets/nebula-hero.gif)

<sub>Real GPT-6 Luna sessions, replayed in the app. Typing and model waits are shortened; the timeline below shows the real times of the first lesson.</sub>

## What it does

- **Teaches, then adapts.** Tell it `1/2 + 1/3 = 2/5?` and it repairs that specific misconception, not the textbook definition. Practice stays unanswered until you try; feedback addresses the reasoning you submitted.
- **Keeps one coherent lesson.** Change a premise ("the yard is 10 m, not 8 m") or ask for a different drawing, and the existing blocks and SVG revise in place with the same identity instead of piling up contradictions.
- **Is subject-general.** Mathematics, computing, natural science, economics, humanities and practical skills were exercised with the same prompts, which contain no subject-specific rules.
- **Plans when asked.** Turns a goal into a syllabus you accept, starts lessons from it and tracks coverage. Optional PDF/PPTX sources ground a Study with page and slide citations.
- **Remembers you.** Keeps notes on what clicked, what you struggled with and what you prefer, and uses them in later lessons.

## How it works

Everything behind the first lesson above, on its real timeline:

![Timeline of the 22 model calls behind the lesson: tutor, composer and illustrator calls across four turns, with the drawing made in the background and the tutor returning when it lands](docs/assets/lesson-timeline.svg)

The drawing took 53 seconds, so it runs in the background and the chat stays free. Once it passes the SVG check, the Tutor gets a turn of its own to say what to look at first.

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
- **Revisions are a protocol, not a prompt.** `revise_canvas` is preview-then-commit: the first call returns the selected blocks and their neighbors without mutating anything, and the second commits an id-preserving rewrite. The learner's own message goes verbatim to the Composer as the objective. This came out of eval traces: the Tutor was inventing near-miss block UUIDs, getting rejected, then narrowing the edit and appending contradicting sections. On canvases of up to 60 blocks, the tool schema now offers the exact live block ids as an enum, so a near-miss id cannot be expressed. In the six closure journeys the Tutor stopped appending contradicting sections: the economics canvas stayed at 7 blocks, where it had grown to 11 before.
- **Visuals have failure paths.** Generated SVG passes an allowlist sanitizer on the server and again in the browser. A failed illustration shows a fallback instead of silently disappearing. Safety is enforced in code. Drawing faithfulness is judged in the evals, because a sanitizer cannot check it.
- **Local-first on purpose.** One backend worker, in-process execution and Postgres as the only moving part: no queue, vector store or orchestration service to operate. Scaling out would mean changing those boundaries, and that is a deliberate tradeoff.

Start reading at [the patch service](backend/app/canvas/service.py), [the Tutor's tools](backend/app/agents/tutor/agent.py) and [the SVG sanitizer](backend/app/canvas/sanitizer.py). Their contracts are in the [stream/recovery](backend/tests/seam/test_stream_protocol.py), [revision](backend/tests/test_revise_path.py) and [adversarial SVG](backend/tests/test_svg_sanitizer.py) tests.

## Evaluation

Deterministic CI checks contracts: real-Postgres backend tests, frontend interaction tests, generated stream types, lint, types and a production build. CI cannot show whether it teaches well, so that was measured separately with real models, under a hard budget:

| Stage | What ran | Result |
| --- | --- | --- |
| Short cases | 12 development + 6 held-out conversations across six subject families ([Pydantic Evals dataset](backend/evals/teaching_cases.json)) | Baseline 9/12 → 12/12 development and 6/6 held out after one general refinement (at `b16ab96`, judged by a separate model) |
| Long journeys | Agent-operated sessions: an agent plays the learner from fixed move briefs (5–9 moves each), seeing only learner-visible output, with real wrong answers, premise changes, visual revisions, reloads and continuation | Six development journeys, then repeated rounds on the hardest (economics). The recurring failure was traced to tool-level causes and fixed with the revision protocol above plus general prompt edits, with no subject-specific rules. An earlier reserved set (SQL, osmosis, poetry), run on a previous candidate, is retained |
| Reserved final set | Three new journeys (geometry, chemistry, conditional logic), briefs and rubric frozen before the candidate existed, opened only after freezing it | Review by a separate Claude Opus instance against the frozen rubric: **0 major defects (10 minor), all three ready to demonstrate** |

All requests go through the application's real services and a disposable database, with SDK retries off, no provider fallback and no paid judge. A shared ledger reserves a conservative cost before every request and never resets: 1,329 requests in total, **US$3.69 accounted against a US$4.50 ceiling**, including the reserve kept for one request whose charge is unknown. The usage-priced estimate is about US$0.67. Median turn time across the closure runs was 25 s (max 90 s), measured to a settled turn and including specialist and illustration work, which the harness settles sequentially. Learner-visible transcripts, block payloads, the independent review and costs are in [final-validation-2026-09-27.json](backend/evals/artifacts/final-validation-2026-09-27.json); earlier stages are in [real-teaching-2026-09-26.json](backend/evals/artifacts/real-teaching-2026-09-26.json), and setup, migration, browser and dependency checks in the [verification record](docs/assets/verification.json). Failures are kept alongside the passing runs.

To reproduce, run `cd backend && uv run python -m evals.real_teaching --split development --database-url <disposable-db> --output-dir <dir> --ledger <path-outside-repo>`. It requires `OPENAI_API_KEY`, spends money, refuses provider fallback and only accepts the dedicated evaluation database. `--journey-name`, `--family` and `--initial-message` start an interactive journey whose learner moves are read from stdin.

Known limits, stated plainly:

- **Implicit premises can be dropped.** In the hardest economics case (a partly refundable ticket), a revision kept the correct forward cost but lost the implicit original payment and its sunk share.
- **Revision polish.** A revision can leave one stale heading or callout for a turn, and revised misconception blocks sometimes paraphrase a claim the learner never made.
- **Drawings are occasionally wrong.** A generated diagram can have a geometry error: one malformed pie sector in the closure runs, and an incorrect automaton in an earlier stage. The pie was redrawn correctly once the learner pointed it out.
- **Small samples.** Each journey ran once on one model (GPT-6 Luna). The closure conversations are mostly in Brazilian Portuguese, with one in English.
- **Agent-operated journeys are bounded evidence** about behavior. They do not prove that people learn.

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

`FAKE_MODEL=1` runs the real application with scripted model responses, which is enough to explore the interface (`make seed-review` adds a populated learner). For real teaching, set `OPENAI_API_KEY` and `GOOGLE_API_KEY` in `backend/.env` and drop `FAKE_MODEL`. Gemini is the configured cross-provider availability fallback. Calls cost money. The app has ownership-scoped services but **no authentication**, so keep it on localhost. Set `LOGFIRE_TOKEN` to export lifecycle, agent and tool traces to a private Logfire project. Content and SQL spans are opt-in.

```bash
FAKE_MODEL=1 make verify && (cd frontend && npm run build)   # the CI checks
```

## Stack

FastAPI · Pydantic AI · PostgreSQL · SQLAlchemy/Alembic · React 19 · Vite · TypeScript · Tailwind · KaTeX · Logfire. Backend code is domain-first under `backend/app/` (`agents/`, `canvas/`, `runs/`, `studies/`, …); the frontend has one SSE client and one renderer per block type.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): domain model, agents and tools, canvas patch engine, run loop and streaming, context and memory, persistence, and the standard for model-facing surfaces. The prompts themselves live in code.
- [Design system and UX](docs/ARCHITECTURE.md#12-design-system-and-ux): visual rules, motion and experience invariants.
- [Repository instructions](AGENTS.md): conventions for humans and coding agents.

## License

[MIT](LICENSE).
