# Nebula v1 recon report (2026-07-18)

*Produced by an Explore agent at the start of the v2 definition round; preserved verbatim-ish for steps 4–5 of `NEBULA_V2_SPEC.md` (data model, stack, pain signals). Paths relative to the nebula repo root.*

## 1. Teaching/pedagogy guidance

**Primary file: `backend/app/generation/prompts.py`** — 1,011 lines, ~7,264 words (~46KB). Slides-path system prompt, rendered via `format_system_prompt(language)` substituting `{language}`, `{input_section}`, `{grounding_guideline}` into one `BASE_PROMPT`.

Three descendants of the same doctrine, decreasing size:

| File | Lines / words | Role |
|---|---|---|
| `backend/app/generation/prompts.py` | 1,011 / ~7,264 | Full doctrine — slides path, one giant call |
| `backend/app/learn/planner_prompts.py` | 184 / ~1,871 | Condensed to planning heuristics — topic-path outline stage |
| `backend/app/generation/workers/prompts.py` + `workers/base.py` | 193+59 lines / ~1,504 | Per-block-type schema addenda — topic-path rendering stage |

Structure of the full doctrine: persona/voice + banned hype phrases (PT-BR examples); four named theories (Cognitive Load — Sweller; Dual Coding — Paivio; ICAP — Chi; Desirable Difficulties — Bjork) each with actionable implication; a mandatory 5-phase "Transformation Framework" (analyze/classify → 3-part opening → elaboration via 5 named techniques incl. Gentner structure-mapping analogies → active engagement every ~4–6 blocks → structure for retention); full block specs with BAD/GOOD examples and inline research citations (worked-example effect d=0.48–0.73; refutational text g=0.41; pretesting d=0.45–1.1; retrieval practice g=0.50–0.73); a decision-framework table (concept type → block); 11 content guidelines (Two-Block Rule, concreteness fading, progressive disclosure, meta-content filtering, etc.).

Planner variant adds Mayer's pre-training principle and a 9-step planning algorithm (decompose → prerequisite graph → core insight → 4–8 section clusters → order concrete-before-abstract → semantic section colors → engagement per section → 3–6 block briefs per section → preamble), plus a Revision Mode for feedback like "make it shorter". Worker variant has no theory: voice + JSON rules + 5–20-line per-type addenda.

## 2. Study generation flow (two pipelines, one output schema `generation/schemas.py::StudyContent`)

**Path A — slides (single multimodal call):** `POST /studies` (pptx/pdf ≤50MB → Supabase Storage, `Study` row `status=processing`) → client opens `GET /studies/{id}/stream` (SSE) → detached asyncio task (`InProcessStudyEventBus` in `core/events.py`) → `generation/parser.py` extracts `ParsedSlides` (text + notes + images) → images uploaded in parallel → **one Pydantic AI call to Gemini 2.5 Flash** with entire deck inline (`BinaryContent`) + full doctrine, `output_type=StudyContent` → normalizer → validator (grounding: every block needs `source_slides` in range) → saved to `Study.blocks` JSONB.

**Path B — topic intake → plan → parallel section render:** `POST /learn/chat` SSE intake (`learn/prompts.py::INTAKE_SYSTEM_PROMPT`, 39 lines, "planning assistant not a teacher", gathers topic+level, ends via tool `signal_ready_to_plan(scope_summary)` — explicit fix replacing an earlier `[[READY_TO_GENERATE]]` string marker) → `POST /learn/plan` → `learn/planner.py::plan_study`, **OpenAI `gpt-4.1-mini` Structured Outputs** (docstring records why not Gemini: nested schema overflows Gemini's grammar compiler, 400 INVALID_ARGUMENT) → `StudyOutline` (title, scope, core_insight, prerequisites, preamble blocks, 1–8 sections each with heading/color/goal/concepts/`PlannedBlock{type, brief}` ≤8) → outline preview + revision loop → `POST /studies/from-topic` persists transcript + confirmed outline → same SSE stream endpoint routes to `_render_topic_by_sections`: all sections in parallel, then **one LLM call per PlannedBlock** (`gpt-4o-mini` default, OpenAI-compatible base_url swappable), headings synthesized locally, exhausted-retry workers **degrade silently to TextBlock containing the brief** (`blk_degraded`), merge + renumber + validate + save.

## 3. Widget/block catalog (16 types; union `Block` in `backend/app/generation/schemas.py`; frontend dispatch `frontend/src/features/study/blocks/BlockRenderer.tsx`)

heading (levels, semantic colors) · text (inline md, default/lead) · callout (info/warning/tip/example/definition) · key_points (items+icons ≤7) · comparison (table/cards layouts, columns of dimension/value) · timeline (h/v, steps+icons) · diagram (flowchart/tree/graph/er/cycle; nodes+edges validated server-side; rendered with @xyflow/react + @dagrejs/dagre, lazy-loaded) · formula (KaTeX + variable legend) · code (Shiki) · image_ref (slide/image indices + alt/explanation; URL joined post-generation, dropped silently if upload failed) · interactive (4 config variants: slider-chart, toggle-comparison, input-output, step-simulator; hand-written `safe-expr.ts` 297 lines + `safe-regex.ts` sandboxes) · quiz (MC/TF/fill-blank + explanation) · analogy (base/target domains, mappings, breaks) · worked_example (problem, subgoal-labeled steps with action+reasoning, takeaway) · misconception (wrong/why_wrong/correct) · predict_reveal (question/hint/answer).

All 16 wired end to end. The 4 newest (analogy, worked_example, misconception, predict_reveal) lack `.test.tsx` files. `AnimatedBlock.tsx`/`StudyAccent.tsx` are shared wrappers, not blocks. `backend/app/generation/router.py` is an empty APIRouter still mounted at `/generation` (dead scaffold).

## 4. Slides pipeline

pptx/pdf only, 50MB cap, enforced both sides. `generation/parser.py`: python-pptx (shape text frames per slide + speaker notes) / PyMuPDF (`page.get_text()`, no notes), via `asyncio.to_thread`. Images: pptx shape `.image.blob`; pdf `page.get_images()` + `extract_image(xref)`, unsupported types silently skipped. Uniform `ParsedSlides{slides[{number,text,notes,images[{data,mime,slide,index}]}], total_slides}`. Images → Supabase Storage `studies/{id}/images/slideN_imgM.ext` (concurrency 8), raw bytes also fed inline to the model; URL mapping joined back onto `image_ref` blocks by exact (slide, index) match, silent drop on mismatch.

## 5. Data model & persistence

PostgreSQL 16 (docker-compose), asyncpg, SQLAlchemy 2.0 async (`Mapped` style), Alembic (6 migrations). `core/database.py::get_db` auto-commit/rollback dependency; services call SQLAlchemy directly (no repository layer). Three tables:

- **folders**: id UUID PK, name, parent_id self-FK CASCADE (hierarchy), timestamps.
- **studies**: id, folder_id (nullable FK), title, summary, status CHECK(processing/ready/failed), language, source_filename, source_file_url, source_type CHECK(file/topic), source_text (raw transcript JSON for topic studies), source_outline JSONB, total_slides, blocks JSONB, generated_at, timestamps. One table doing double duty for both paths via nullable/CHECK columns.
- **chat_sessions**: id, study_id FK CASCADE, title, block_context JSONB ({id,type} pin), messages JSONB [{role,content}], timestamps.

**No auth anywhere** (no User model; CORS locked to localhost:5173; README: "single-user developer setup only"). File storage: Supabase Storage bucket `studydocs` via raw httpx bearer calls (`core/supabase.py`), not the SDK.

## 6. Stack & structure

Backend: FastAPI, domain-first packages (`folders/ studies/ generation/ chat/ learn/`, each router/service/schemas/models) + `core/` (config via pydantic-settings, database, exceptions with domain-exception handlers, events (in-process SSE pub/sub), llm_history, supabase, tracing=Logfire). **Pydantic AI ≥1.94 everywhere** — module-level singleton `Agent[Deps, Output]`, `@agent.instructions` dynamic prompts, `@agent.tool`, `output_type=` structured output. Providers: Gemini 2.5 Flash (GoogleModel, slides only, thinking budget dynamic) + OpenAI-compatible for everything else (intake/planner/workers/tutor chat). Logfire instruments all (no-op without token). SSE via sse-starlette on 3 endpoints (`/studies/{id}/stream`, `/studies/{id}/chat`, `/learn/chat`); everything else request/response. No Celery/Redis; detached asyncio tasks + in-process bus, with swap points documented in comments. Tests: pytest-asyncio against a real Postgres test DB, 17 files.

Frontend: Vite 8 + TS + React 19; react-router v7 (`/library /upload /learn /settings /study/:id` under one AppLayout); **no global state lib, no TanStack Query** — hand-rolled fetch + SSE parsing duplicated across `useIntakeChatStream.ts`, `hooks/useStudyStream.ts`, `features/study/chat/useChatStream.ts`; Tailwind v4 CSS-first + shadcn/ui + custom "atmosphere" glass-morphism layer + Framer Motion; KaTeX, Shiki, @xyflow/react + dagre, react-markdown, hand-written safe-expr/safe-regex sandboxes. Vitest + RTL co-located.

## 7. Pain signals (v2 must learn from)

- **Provider churn on structured output**: repeated commits fighting Gemini's schema/grammar-compiler limits; planner+workers ported to OpenAI mid-project; decision records live in code comments. → Pick the structured-output provider deliberately, up front.
- **Two structurally different pipelines** for one output schema (giant multimodal call vs 3-tier planner/worker fan-out) sharing almost no code.
- **Silent graceful degradation**: failed workers become plain TextBlocks with only a Logfire warning; user can't tell. → v2: degradation must be visible.
- Dead `/generation` router still mounted; README references deleted `core/llm_retry.py` and a nonexistent PLAN.md (docs drifted after the Pydantic AI migration).
- Self-acknowledged gaps in README: no eval harness, no threat model (prompt injection/source faithfulness/academic integrity), minimum-viable mobile, no auth/sharing/billing, no upload virus scanning.
- **No shared frontend data/streaming abstraction**: SSE parsing hand-rolled ~3×; no caching/retry semantics. v2 has far more streaming surface → one shared stream layer is mandatory.
- `StudyUpdate.folder_id` overloads `None` as "don't change", silently foreclosing "move to root".
- **In-memory-only job state**: restart orphans in-flight generation; startup sweep flips them to failed; no resumability.
- **No incremental block streaming to the client** despite parallel backend rendering — client only gets progress percentages; full study appears only at the end.

## 10-second summary

v1 is a single-user FastAPI+React app that turns slides or a short intake into a fixed, non-interactive JSONB "study" (16 pedagogically-grounded block types; genuinely thorough learning-science prompt suite), plus a bolt-on read-only Q&A chat per study. Its core structural limitation for v2: everything terminates in one immutable document — no persistent evolving state, no chat-that-modifies-the-canvas, no incremental delivery, no user model, no durable jobs.
