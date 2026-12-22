# Nebula

[![CI](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml/badge.svg)](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml)

**An AI tutor that teaches on a live canvas.** Ask about anything you're stuck on, and it builds the lesson beside the chat: explanations, drawings and questions that change as you learn.

Designed and engineered by Estéfano Tuyama Gerassi, working with coding agents, mostly Claude Code. FastAPI, Pydantic AI, PostgreSQL, React 19 and TypeScript.

![Nebula in a minute: a question becomes a lesson, a drawing of the learner's example, a quiz with feedback, a study plan for an exam, and a lesson from a PDF with page citations](docs/assets/nebula-hero.gif)

<sub>Real GPT-6 Luna sessions, replayed in the app. Typing and model waits are shortened; the timeline below shows the real times of the first lesson.</sub>

## What it does

- **Builds the lesson as you watch.** Text, formulas, tables, code and charts land on the canvas while the chat stays short.
- **Draws your example.** Ask for a picture of your own sentence or problem, and it draws one with labels.
- **Tests you, then answers your reasoning.** Answers stay hidden until you try. If you say `1/2 + 1/3 = 2/5`, it works on that mistake instead of repeating the textbook.
- **Revises instead of piling up.** Change a number or a premise and the lesson updates in place.
- **Plans for a goal.** Give it an exam and a date, accept the plan, and follow it lesson by lesson.
- **Teaches from your material.** Add a PDF or slides and see which page each part came from.
- **Remembers you.** Keeps notes on what clicked, what you struggled with and what you prefer, and uses them in later lessons.

The same prompts teach maths, computing, science, economics, humanities and practical skills. They contain no subject-specific rules.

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

The **Tutor** is the only one that talks to the learner. It hands work to three specialists: the **Composer** writes the canvas, the **Illustrator** draws and the **Planner** makes study plans. They get self-contained briefs, never the transcript.

The decisions that matter:

- **Models propose; services commit.** Agents never touch the database. Every canvas change is validated and versioned in Postgres before it streams, so a reload or a dropped connection replays the saved events in order.
- **Context is rebuilt every turn.** The model sees a projection of saved state (goal, plan, memory, a canvas digest, a summary and recent turns), not an ever-growing chat history.
- **Fix the tool before the prompt.** The Tutor kept inventing block ids and adding contradicting sections, so the revision tool now offers only ids that exist (on canvases of up to 60 blocks) and shows the current blocks before it changes them. [How the traces led there](docs/EVALUATION.md#the-bug-the-long-journeys-found).
- **Drawings can fail safely.** Generated SVG is sanitized on the server and again in the browser, and a failed drawing shows a fallback. Whether a drawing is right is judged in the evals, because a sanitizer cannot check it.
- **Small on purpose.** One backend worker and Postgres, with no queue, vector store or orchestration service. Scaling out would mean changing that, and it is a deliberate tradeoff.

**Where the idea came from.** I first built this pattern, an agent that works on a live canvas while you talk to it, at Argonautas: it is how Jacques, a legal research agent, works. Nebula is my own project and applies it to learning. The approach carried over; the code was written for Nebula. [More on the origin](docs/ARCHITECTURE.md#origin).

Start reading at [the patch service](backend/app/canvas/service.py), [the Tutor's tools](backend/app/agents/tutor/agent.py) and [the SVG sanitizer](backend/app/canvas/sanitizer.py). Their contracts are in the [stream/recovery](backend/tests/seam/test_stream_protocol.py), [revision](backend/tests/test_revise_path.py) and [adversarial SVG](backend/tests/test_svg_sanitizer.py) tests.

## Does it teach well?

Tests cannot answer that, so I ran it with real models and a hard spending cap.

| What ran | Result |
| --- | --- |
| Three final lessons, with the brief and rubric frozen before the final version existed | A separate Claude Opus reviewer found **0 major defects** and 10 minor ones, and judged all three ready to demonstrate |
| 18 short conversations across six subject families | Judged by a separate model: 12 development cases went from 9 passing to 12, and all 6 held-out cases passed |
| Cost of all 1,329 model requests | About US$0.67 estimated from usage, or US$3.69 counted conservatively against a US$4.50 cap |

**Known limits:** a revision can drop something you only implied or leave an old heading behind for a turn, and a drawing is occasionally wrong. The samples are small, on one model, with an agent playing the learner, so they do not prove that people learn.

[Method, failures and evidence](docs/EVALUATION.md)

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

## Documentation

- [Architecture](docs/ARCHITECTURE.md): domain model, agents and tools, canvas patch engine, run loop and streaming, context and memory, persistence, and the standard for model-facing surfaces. The prompts themselves live in code.
- [Evaluation](docs/EVALUATION.md): method, stages, failures, limits and how to reproduce it.
- [Design system and UX](docs/ARCHITECTURE.md#12-design-system-and-ux): visual rules, motion and experience invariants.
- [Repository instructions](AGENTS.md): conventions for humans and coding agents.

## License

[Apache 2.0](LICENSE).
