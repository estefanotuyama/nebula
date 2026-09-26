# Nebula

[![CI](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml/badge.svg)](https://github.com/estefanotuyama/nebula/actions/workflows/ci.yml)

An AI tutor with a persistent learning canvas beside the conversation. Ask about a subject, work through an example, point at a confusing block, or build a learning plan. Explanations, practice and visuals stay in the Study when you return. PDF/PPTX material is optional.

Nebula is a local, single-user AI-engineering portfolio project, built with **FastAPI, Pydantic AI, PostgreSQL, React and TypeScript**. It demonstrates agent delegation over durable application state. It is not a publicly hosted service or a claim of proven learning effectiveness.

## Try it locally

Requires Python 3.12, Node 20+, [uv](https://docs.astral.sh/uv/) and a running Docker engine. Run from the repository root. Port 5432 must be free; stop a conflicting local Postgres first, without deleting its data.

```bash
cp backend/.env.example backend/.env     # fresh checkout only; preserve an existing .env
make backend-up
(cd backend && uv sync --all-groups --locked)
make backend-migrate
(cd frontend && npm ci)
make seed
```

Leave provider keys and `LOGFIRE_TOKEN` empty for this walkthrough. Start the apps in separate terminals:

```bash
FAKE_MODEL=1 make bdev   # backend at localhost:8031
make fdev                # browser at localhost:5173
```

Open [localhost:5173](http://localhost:5173). `FAKE_MODEL=1` exercises the real application with scripted model responses; it does **not** generate useful lessons for arbitrary subjects. Dependencies need downloading during setup, but fake execution needs no provider account. `make seed-review` adds a populated synthetic learner fixture for inspecting the interface.

For real teaching, configure provider keys in `backend/.env` and run without `FAKE_MODEL=1`. The default primary is GPT-6 Luna; provider fallbacks and role-specific reasoning are explicit in [configuration](backend/app/core/config.py) and the [model roster](docs/NEBULA_V2_SPEC.md#61-models--providers). Real calls incur costs. Keep the app local: it has ownership-scoped services, but **no authentication**.

Data lives in the Compose Postgres volume and `backend/var/assets`. Migrate existing databases before starting a newer checkout. Tests use `TEST_DATABASE_URL`, whose tables are created and dropped by fixtures: never point it at your learner database. `make reset-db` destroys local database and asset data; it is not a setup step.

## Recorded walkthrough

These are captures of the running frontend, backend and a disposable Postgres database, using **`FAKE_MODEL=1`** and synthetic data. They demonstrate the interaction, not probability instruction, real-model quality or provider latency. No learner conversations or course materials are included. [Capture provenance](docs/assets/walkthrough.json).

1. Send `I want to master probability.` in a new Study. The fake fixture returns a two-lesson plan. Click **Accept plan**.

   ![Synthetic accepted plan with the Start first lesson action](docs/assets/fake-plan.jpg)

2. Click **Start first lesson**. The lesson opens with its Topic breadcrumb and a persistent canvas. Reload, then use the Topic breadcrumb to return to the plan.

   ![Synthetic Foundations lesson with chat and persistent canvas](docs/assets/fake-lesson.jpg)

## Engineering decisions

```mermaid
flowchart LR
    UI[Chat + canvas] -->|HTTP commands| APP[Application services]
    APP --> T[Tutor]
    T --> C[Composer]
    T --> P[Planner]
    C --> I[Async Illustrator]
    T -->|typed tool calls| APP
    C -->|bounded patches| APP
    P -->|typed plan| APP
    I -->|validated SVG or fallback| APP
    APP -->|commit state + events| DB[(Postgres)]
    DB -->|ordered replay| SSE[SSE]
    SSE --> UI
```

- **One conversation owner.** Tutor owns chat and delegates bounded tasks. Composer writes canvas segments; Planner returns a syllabus; Illustrator returns SVG. Specialists receive scoped briefs, not another Study's transcript.
- **Models propose; services commit.** The patch service validates ownership, payloads, expected versions and batch limits. Agents never receive database sessions. Revision preserves block identity.
- **Durability before streaming.** Canvas changes and their events commit together. Per-Study sequence numbers, command receipts and snapshot recovery handle retry and reconnect. Chat deltas are transient; completed messages are durable.
- **Context is a projection.** Each Tutor turn loads current state, bounded scoped memory, a canvas digest, the summary and subsequent history. At the default 200k per-request input-token threshold, compaction summarizes history without deleting the UI transcript.
- **Memory is application-owned.** User preferences and Topic notes have separate scopes, deterministic ranking and injection limits. Models receive delimited prose; durable identities, validation and same-turn refresh stay in the application.
- **Visuals have failure paths.** Typed blocks cover common representations. Subject-specific SVG passes an allowlist sanitizer and browser re-sanitization. Failed illustrations expose a fallback rather than silently disappearing.

The local-first tradeoff is deliberate: one backend worker, in-process execution and wakeups, durable Postgres state. There is no queue service, vector database or generic agent framework to operate. Horizontal scaling would require changing those boundaries.

For a technical walkthrough, follow three decisions and their evidence:

1. [Patch commits](backend/app/canvas/service.py) → [stream/recovery tests](backend/tests/seam/test_stream_protocol.py): durable events instead of treating streamed tokens as application state.
2. [Tutor delegation](backend/app/agents/tutor/agent.py) → [revision](backend/tests/test_revise_path.py) and [memory-context tests](backend/tests/test_memory_prompts.py): bounded specialists without losing the learner's current lesson or preferences.
3. [SVG sanitizer](backend/app/canvas/sanitizer.py) → [adversarial fixtures](backend/tests/test_svg_sanitizer.py): enforce safety in code, then separately judge whether the drawing teaches correctly.

## Verification and its limits

CI checks backend lint/types, generated stream contracts and real-Postgres tests; frontend lint/types, interaction tests and the production build. To reproduce the normal checks against the disposable test database:

```bash
FAKE_MODEL=1 make verify
(cd frontend && npm run build)
```

`make verify` does not include the production build, so run both commands. Browser QA separately checks desktop layout, keyboard interaction and integrated recovery. A green component test is not visual evidence.

The [closure verification record](docs/assets/verification.json) names the tested commits, CI, disposable migration checks, browser journeys and remaining proof limits.

The [Pydantic Evals dataset](backend/evals/teaching_cases.json) defines 12 development and 6 held-out conversations across six subject families. Rubrics cover correctness, clarity, adaptation and appropriate representation. Only **two fake smoke cases** were executed; provider calls and telemetry export were disabled. Their [saved report and independent review](backend/evals/artifacts/fake-smoke-2026-09-26.json) show passing persistence/evaluator contracts and **unacceptable teaching from the generic fake**. That is not a Luna score. Real-model teaching quality, generated-visual correctness and learning effectiveness remain unverified by this release work.

The optional smoke is guarded to use only a dedicated `nebula_eval_smoke` database on localhost:55443. With a disposable Postgres instance at that address:

```bash
cd backend
FAKE_MODEL=1 \
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55443/nebula_eval_smoke \
NEBULA_SMOKE_ARTIFACT=/tmp/nebula-fake-smoke.json \
uv run pytest tests/test_teaching_evals.py::test_two_fake_cases_use_the_study_lifecycle_and_save_report -q
```

That report contains simulated usage/timing, not provider billing or real latency. Paid evaluation is outside this verification, requires separate approval and is not part of deterministic CI.

## Tracing and costs

Set `LOGFIRE_TOKEN` to export traces to a private Logfire project. Lifecycle and native agent/model/tool spans use the Study as conversation identity, with the application run tracked separately. First-block latency is measured at the successful commit, not tool completion.

Model content and SQL spans are off by default. `LOGFIRE_PYDANTIC_AI_INCLUDE_CONTENT=1` enables conversation/tool content; `LOGFIRE_SQLALCHEMY_ENABLED=1` enables query spans for investigations. Both may expose sensitive material. Native exception messages and stack traces are retained, so even default telemetry belongs in a private diagnostic project.

`cd backend && uv run python scripts/cost_report.py` reports recorded model-priced completed-run **lower-bound subtotals**, not a bill. Missing usage, failed/cancelled attempts and detached work can make the totals incomplete. No real-provider spend was used for the portfolio-closure verification.

## Current boundaries

- PDF/PPTX grounding uses extracted **text**, not understanding of embedded figures. Modest sources share one bounded grounding pack; semester-scale retrieval is deferred.
- Coverage means an objective was taught, not mastery measured. Saved memory does not itself prove adaptation.
- Desktop is the target; mobile redesign, interactive simulators and spaced repetition are deferred.
- Prompt boundaries and service validation reduce risk; they do not prove resistance to every prompt injection or factual error.
- No public authentication, deployment, billing or multi-worker operation. Do not expose the development servers to untrusted networks.

## Documentation

- [Product and architecture specification](docs/NEBULA_V2_SPEC.md) — behavior, persistence, protocol, tradeoffs and release criteria.
- [UX](docs/UX.md) — experience, visual rules and browser checks.
- [Prompting standard](docs/PROMPTING.md) — ownership of model-facing instructions; actual prompts remain in code.
- [Repository instructions](AGENTS.md) — code, comments, tests and contribution conventions. `CLAUDE.md` is only its import adapter.

Historical plans and audits live in Git history, not a second documentation tree. v1 is preserved on `v1` / `v1-final`.

## License

[MIT](LICENSE).
