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

The [verification record](docs/assets/verification.json) names the tested commits, CI, disposable migration checks, browser journeys and remaining proof limits. The initial technical verification is complete; the later real-teaching quality gate is not.

The [Pydantic Evals dataset](backend/evals/teaching_cases.json) contains 12 development and 6 held-out conversations across six subject families. Real Luna runs exercise the application services and disposable PostgreSQL; a Codex subagent judges saved chat, canvas and rendered visuals for correctness, clarity, adaptation and appropriate representation. [Outputs, judgments and request receipts](backend/evals/artifacts/real-teaching-2026-09-26.json) retain the failed baseline as well as the final candidate.

In the initial short-case stage at `b16ab96`, the baseline passed 9/12 development cases: it produced a contradictory worked trace, interrupted a practice turn, and misattributed supplemental plan content. One general refinement clarified existing instructions and allowed two bounded Composer correction retries. That candidate passed 12/12 development and 6/6 held-out conversations under the unchanged four-dimension rubric, without tuning on held-out results. One literal case property was missed: the off-by-one explanation used three items rather than the metadata's two-item example, while demonstrating the correct fix. These are scripted case judgments, not exact compliance with every case property, a population accuracy estimate or proof that people learned. No subject-specific recipes or expected answers were added to production prompts.

Two initial visual probes produced correct, rendered automaton and triangle SVGs. At that stage, the triangle's follow-up annotation failed because in-place illustration editing was unsupported. Revision support subsequently landed, but a later automaton drawing had incorrect arrows and a triangle edit still failed; retained tool-completion receipts are not treated as visual-quality passes. Initial captures also showed dense paragraphs, table-rendering and caption weaknesses; later fixes addressed the table and caption issues. Some later sessions still show repetition or occasional density, while constrained-width scrolling remains a layout tradeoff.

The continuation used six longer operator-driven development journeys, four first-refinement journeys, a second economics refinement, and three fresh final journeys. They include real pinned-answer interaction, a plan-to-lesson transition, restored Studies and saved visual revisions. Bounded reviews of the frozen [PR #204 candidate](https://github.com/estefanotuyama/nebula/pull/204) judged the SQL and poetry sessions ready to demonstrate and found the osmosis lesson and visual revision coherent. Yet the economics development journey still leaves an old contradictory premise for one turn, repeats the just-taught reasoning as an ostensibly unanswered exercise, and later denies a stated premise. **The teaching-quality gate remains unmet; PR #204 is open, not merged into `master`.** These authored journeys and artifact replays do not prove browser quiz submission or human learning.

Across all stages, including failures, specialists and retries, the shared ledger settled 738 requests: **US$0.305468 usage-based estimate**, with **US$1.655169 conservatively accounted** against the US$4.50 ceiling. These are estimates/guard accounting, not an invoice. No paid judge, fallback provider or telemetry export was used.

In the initial short-case stage, median completed Tutor-turn time was 19.0 seconds in candidate development and 19.4 seconds held out. The slowest development turn took 95.0 seconds, including 74.3 seconds inside its initial provider request; network versus provider time is not separated. First-canvas-commit medians were 12.5 and 13.2 seconds respectively, but a heading can commit first, so these are **not time-to-useful-explanation measurements**. Illustration jobs were settled sequentially by the harness, unlike the live asynchronous UI. No latency improvement is claimed from this small sample.

The optional smoke is guarded to use only a dedicated `nebula_eval_smoke` database on localhost:55443. With a disposable Postgres instance at that address:

```bash
cd backend
FAKE_MODEL=1 \
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:55443/nebula_eval_smoke \
NEBULA_SMOKE_ARTIFACT=/tmp/nebula-fake-smoke.json \
uv run pytest tests/test_teaching_evals.py::test_two_fake_cases_use_the_study_lifecycle_and_save_report -q
```

That [fake report](backend/evals/artifacts/fake-smoke-2026-09-26.json) contains simulated usage/timing and unacceptable generic fake teaching, not a Luna quality score. Real calls are opt-in and never part of deterministic CI. To reproduce them, migrate a dedicated `nebula_teaching_eval` PostgreSQL database at localhost:55448, provide `OPENAI_API_KEY` explicitly in the environment, and run from a clean committed checkout:

```bash
cd backend
uv run python -m evals.real_teaching --split development \
  --database-url postgresql+asyncpg://postgres:postgres@127.0.0.1:55448/nebula_teaching_eval \
  --ledger /tmp/nebula-real-eval/requests.jsonl \
  --output-dir /tmp/nebula-real-eval/development-attempt
```

Use the **same ledger** for every attempt and the later `--split held_out` run, with separate output directories. Never reset it to replenish the allowance. The runner reserves a conservative per-request cost before sending, retains unknown charges, disables fallback/SDK retries and refuses to use the learner database. Judge actual outputs separately; a completed run is not a quality pass.

## Tracing and costs

Set `LOGFIRE_TOKEN` to export traces to a private Logfire project. Lifecycle and native agent/model/tool spans use the Study as conversation identity, with the application run tracked separately. First-block latency is measured at the successful commit, not tool completion.

Model content and SQL spans are off by default. `LOGFIRE_PYDANTIC_AI_INCLUDE_CONTENT=1` enables conversation/tool content; `LOGFIRE_SQLALCHEMY_ENABLED=1` enables query spans for investigations. Both may expose sensitive material. Native exception messages and stack traces are retained, so even default telemetry belongs in a private diagnostic project.

`cd backend && uv run python scripts/cost_report.py` reports recorded model-priced completed-run **lower-bound subtotals**, not a bill. Missing usage, failed/cancelled attempts and detached work can make the totals incomplete. The separate real-teaching ledger above accounts for every target request, including failed attempts and specialists.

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
