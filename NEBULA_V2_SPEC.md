# Nebula v2 — Spec

**Status: DEFINITION ROUND COMPLETE** (2026-07-18, sections 0–7 closed). This file is the single source of truth for the v2 pivot: decisions, interaction model, architecture, and stack. Implementation guidance lives in `AGENTS.md`; this specification remains normative.

Nebula v2 is the rebirth of Nebula as a fully agentic conversational learning product — the Jacques pattern applied to learning. It is the public, playable portfolio proof (see workstation `CAREER.md`), which means the spec optimizes for: a core loop that feels magical, production rigor visible in the code, and a hard stop condition.

## Locked decisions

- **Fully agentic, Jacques pattern:** a conversational agent actively drives a live content canvas. No forms, no wizard flows.
- **Stack:** Python backend — FastAPI + Pydantic AI (Pydantic v2). Frontend — React + Vite. All code and identifiers in English.
- **Architecture mental model stolen from `jacques-api`:** orchestrator agent + tools + sub-agents, SSE streaming to the frontend.
- **Layout:** chat rail + content canvas side by side; chat resizable, up to 50/50 split; canvas gets the larger share by default.
- **Pedagogy is a differentiator:** v1's research-based teaching guidance carries into v2 (placement in the agent architecture TBD in step 3).
- **v1 is evidence, not doctrine.** Its patterns (tiered prompts, block catalog, slides parser) are inputs to re-evaluate on merit, never constraints. Everything can be improved.
- **No modes.** The agent never asks the user to pick a path; source (slides vs. knowledge) and depth (quick answer vs. mastery) are disambiguated in conversation, the way a good tutor would ask. Branching UI is a design smell in this product.

## Definition-round checklist

Order matters: each step constrains the ones after it. Every capability we define gets a tag — **[MVP]**, **[LATER]**, or **[NEVER]** — so the spec can be deep without the build being unbounded.

- [x] **0. Product frame** — who it's for, what it must prove (portfolio job), the MVP razor, first draft of the stop condition
- [x] **1. Core interaction & object model** — Study vs. Plan, entry modes (free-form / slides), a session's lifecycle, what "resuming" means
- [x] **2. Canvas contract & widget catalog** — what the canvas *is* (the agent↔UI contract), the widget set, the diagram answer
- [x] **3. Agent architecture** — orchestrator, tools, sub-agents, where the teaching guidance lives, context-window strategy
- [x] **4. Backend spec** — jacques-api pattern mapping, streaming protocol, data model & persistence, slides pipeline *(closed 2026-07-18: drafted → schema review → Sol audit → hardened → ratified)*
- [x] **5. Frontend spec** — layout, canvas rendering, state management, stream consumption *(closed 2026-07-18, same path)*
- [x] **6. Cross-cutting** — model choice & cost budget, quality/eval story, auth, deployment, abuse control, observability *(closed 2026-07-18: market-scan-backed model assignments + EXP-1/2/3; evals DEFERRED, shape pinned; Logfire; scope tags)*
- [x] **7. MVP cut & stop condition** — scope tags reconciled, repo mechanics decided, stop condition finalized

---

## 0. Product frame

**Closed 2026-07-18.**

- **What this is:** a portfolio project first — the public proof that the Jacques pattern (conversational agent driving a live canvas) is repeatable, applied to learning. Not a business. No revenue, billing, or growth features in scope.
- **The quality bar (the whole product in one sentence):** the user talks to the agent and feels it is *sharp, precise, and can teach them anything*. The feeling of a genuinely great tutor — not a content generator. Every later decision serves this.
- **User #1:** Estéfano himself (real UFSC studying — which is why the slides path matters), then UFSC classmates. "Anyone who wants to learn" is the aspiration; the free-form "teach me X" loop is the priority experience because it's universal and it's the demo.
- **Priority order:** free-form Study loop first; slides as an input source close behind (an *input source*, not a separate mode — see step 1). Neither is [NEVER]; exact build order settled in step 7.
- **Deployment stance:** local-first. No public deploy, auth, or usage gating in the MVP — a public playable version (auth + token-metered free sessions) is a real but [LATER] milestone, unlocked when the product deserves it. Portfolio visibility in the meantime: demo video + case study + clean repo. A "real student touched it" (CAREER.md indicator) is satisfiable via a classmate on a local/private instance.
- **The MVP razor:** to earn [MVP], a capability must either serve the core loop's magic (the great-tutor feeling) or be structurally necessary for it. Portfolio-story value alone earns at most [LATER]. Everything else is [NEVER].
- **Stop condition (first draft — finalized in step 7):** v2 is done when (1) the free-form Study loop works end to end locally and feels great, (2) slides work as an input source, (3) at least one real student other than Estéfano has learned something with it, (4) a small eval/quality harness exists and has been run, (5) the case study + demo video exist. Then stop — write it up, tag it, move on.

## 1. Core interaction & object model

**Closed 2026-07-18.** Container named **Topic**; the centered-chat → split-canvas transition ratified.

### The object model (four objects, no more)

| Object | What it is | Owns |
| --- | --- | --- |
| **Study** | The atomic unit: one conversation + one canvas. Never formally ends; always resumable (reopen = exact restore). Standalone or inside a Topic. | chat transcript, canvas state, Sources |
| **Topic** *(named 2026-07-18 — alternatives rejected as ambiguous or too cute; clarity beats theme)* | The container for a learning goal bigger than one sitting. A *place*, not an interlocutor — it has no chat of its own. Valid with zero Plan. | goal, learner memory, Studies, optional Plan |
| **Plan** | A living syllabus **artifact** — advice, not a container. Authored and revised by the agent through normal study conversation; born on a study's canvas; pinned at Topic level once accepted. Items link to Studies. | syllabus items ↔ coverage state |
| **Source** | Uploaded material (slides/PDF). An input attachable to a Study or a Topic — never a mode. | files + extracted content |

**Learner memory lives on the Topic, not the Plan:** coverage per plan item + learner notes (what clicked, what they struggled with, how they like things explained). Updated opportunistically by agent tool calls mid-conversation. A global per-user memory (topic-independent preferences and background) is **[MVP]** — promoted from [LATER] 2026-07-18; scope split defined in section 3.

### Invariants (the do-not-deviate list)

1. **All conversation happens in Studies.** Topics and Plans are talked *about*, never talked *to*. Exactly one chat concept exists in the product.
2. **No modes.** Source (slides vs. knowledge) and depth (quick vs. mastery) resolve inside the conversation.
3. **The Plan is an artifact; the Topic is the container.** They are not the same object.
4. **Studies never end.** No completion ceremony; coverage/memory updates happen opportunistically as the conversation moves, not on lifecycle events.
5. **No silent mutation of state the user cares about.** Plan drafts and revisions render on the canvas as they happen.
6. **Everything resumes exactly.** Reopening a Study restores chat + canvas as left.
7. **Context windows are per-Study.** Adoption never resets or forks a conversation; a new Study always starts a fresh context. Cross-study continuity flows exclusively through Topic state (plan + learner memory) via the database — never through shared chat history. Corollary: plan acceptance never rolls a conversation into the next lesson — lessons always begin as new Studies.

### Conversation & context

- One conversation per Study, forever. Adoption (plan acceptance) only changes ownership — the conversation continues as what it was, never morphing into lesson delivery. Intake/planning chatter stays quarantined in the planning Study; every lesson opens with a clean, uniformly-injected context.
- A new Study = a fresh context window. The **injection contract** (refined in step 3): teaching doctrine tier + — if inside a Topic — the goal, a plan snapshot with this Study's assignment, and the learner memory. Standalone Studies get the doctrine only. (Same pattern as coding-agent sessions in a project: sessions are fresh, durable state is injected at start.)
- **Named problem forwarded to step 3: the agent's view of its own canvas.** Long studies accumulate widget payloads in history; the agent needs a cheap representation of current canvas state (summaries/references, not full JSON) or long sessions drown. First-class design problem, not an optimization.

### The three surfaces

1. **Home** — one centered composer ("What do you want to learn?"). The full library lives in the AppShell sidebar; a returning learner also gets one quiet continuation link to the most recently active Study. Typing starts a Study. Attaching a file to that same composer is how slides enter.
2. **Study view** — chat + canvas. The conversation starts centered, chat-first; when the agent first renders canvas content, the layout animates — chat compresses to a side rail, the canvas takes the stage (default ~35/65, draggable up to 50/50). Reopening a study that has canvas content opens pre-split. The intake-to-teaching transition is the product's signature moment. *(ratified 2026-07-18)* Studies inside a Topic get a **topic strip** at the top: topic name · current plan item · progress; expanding it (slide-over or modal, build-time choice) shows the full plan outline with a "you are here" marker, items navigating to their Studies. Standalone Studies have no strip.
3. **Topic view** — a pure dashboard, **no chat** (ratified 2026-07-18). Centerpiece: the Plan as an interactive outline — per-item status (done / in progress / next / not started), each item linking to its Study. Primary action: "Continue: *next item*". Secondary: all Studies, chronological (planning session included). A "+ New study" button opens a fresh Study in the Topic with the input focused (chat-first at one click). Conversation only ever happens inside Studies.

Navigation: Home / Topic / Study breadcrumb. Three surfaces, nothing else.

### Canonical flows

- **Quick study:** Home → "explain X" → agent teaches on the canvas. A standalone Study. Done in a sitting, resumable forever.
- **Deep goal (goal-first):** Home → "I want to master LLMs" → agent converses, senses scope → drafts the Plan live on the canvas → user tweaks conversationally → on acceptance the Topic is created, this Study is *adopted* into it, and a "Start first lesson" action appears (chat chip + Topic view). The planning conversation never rolls forward into teaching.
- **Deep goal (study-first):** mid-study ("explain attention") the scope grows → agent offers a Plan → same acceptance mechanic, plus the current Study is mapped to its matching plan item (coverage updates). The conversation continues as what it was; the *next* item opens fresh.
- **The lesson rule (decided 2026-07-18):** plan acceptance never converts the current conversation into the next lesson. Every lesson starts as a new Study — fresh context window, uniform injection (goal + plan position + memory) — started via the action chip, the Topic view, or by just asking (the agent has a start-lesson tool; step 3). Action chips are affordances, not modes; typing must always achieve the same thing.
- **Return visit:** open the Topic → progress + "next up" → click the next Plan item → a new Study opens preloaded with Topic context (goal, memory, plan position) → the tutor picks up already knowing you.
- **Slides:** attach one or more modest decks/PDFs + "teach me this" → a Study grounded across those Sources. Attach a semester-scale corpus → the agent offers a Topic whose Plan derives from the material instead of being invented.

**Scope tags:** Studies, Topics, Plans, learner memory, free-form + multiple modest Sources = [MVP] (per step 0 and user call 2026-07-18: plans are MVP). Semester-scale Source retrieval = [LATER]. Global learner profile = [LATER].

### Diagram

```mermaid
graph LR
  H["Home<br/>one chat input"] -->|first message| S0["Study (standalone)<br/>chat + canvas, never ends"]
  SRC["Source<br/>slides / PDF"] -.->|attach| S0
  SRC -.->|attach| SP
  S0 ==>|"adopted (plan accepted)"| S1
  subgraph SP["Topic — the container"]
    P["Plan<br/>living syllabus artifact"] -->|next item| S2["Study #2"]
    S1["Study #1"] -.->|updates| M["Learner memory<br/>coverage + notes"]
  end
```

## 2. Canvas contract & widget catalog

### The canvas contract — **closed 2026-07-18**

The canvas is a **living document**: a flat, ordered list of **blocks with stable identity**.

- **Flat list, no nesting.** Structure comes from heading blocks; sections exist as a convention the agent reasons about, not as a data-model hierarchy.
- **Agent operations:** append (the default teaching motion), insert, and update/replace by block id — "let me redraw that diagram" edits the block you're looking at. Exact tool surface defined in step 3.
- **Blocks stream in as they're generated** (fixes v1's progress-bar-only delivery). The user watches the lesson being written.
- **The canvas talks back.** User interactions with blocks — quiz answers, predict-reveal flips — flow to the agent as events it can react to in conversation (delivery mechanism in steps 3–4). This feeds teaching ("you missed the quiz on X, let's revisit") and learner memory.
- **Block-pinned chat [MVP]:** the dedicated contextual **Ask about this** action references the block in the conversation; the block itself is not a click target. Inline text-selection → "explain this" is [LATER].
- **Practice is a conversational move, not a surface [decided 2026-07-18]:** "quiz me" → the agent appends quiz blocks. A dedicated practice surface is [LATER] and lives at the **Topic** level (drill everything covered, weighted by learner memory — half a spaced-repetition system), not inside a study. Build only if usage demands it.

### Widget catalog

*Proposed 2026-07-18 from first principles (six jobs a teaching canvas does: explain, show, connect, practice, repair, organize) — pending ratification.*

Each block carries a one-line decision rule; this table seeds the agent's block-choice guidance (step 3).

| Block | Job | Decision rule / notes |
| --- | --- | --- |
| `heading` | organize | Section structure; flat list, headings delimit implicit sections. |
| `text` | explain | The default prose motion. Choose another representation only when it explains the relationship better. |
| `callout` | explain | Semantic emphasis: definition / warning / tip / example. |
| `key_points` | organize | Section-ending summaries; retrieval-friendly endings. |
| `table` **[NEW]** | show | Structured facts: properties, parameters, vocabulary. Not for contrast — that's `comparison`. |
| `comparison` | connect | Discriminative contrast for confusable concepts, side by side. |
| `timeline` | show | Strictly linear sequences (history, ordered steps, no branching). Branching/cyclic → `flow`. |
| `chart` **[NEW]** | show | Quantity and change: line / bar / scatter / function plot. Agent supplies data or expression. Static (hover ok). |
| `formula` | show | KaTeX + variable legend. |
| `code` | show | Syntax-highlighted, with explanation. |
| `image` | show | Generalized from v1 `image_ref`; source-material images (slides path). |
| `flow` | show | Structured node/edge diagrams: processes, pipelines, hierarchies, state machines. Richer than v1 (groups, edge styles), validated, interactive (click node → pinned question). |
| `illustration` **[NEW — the bet]** | show | Agent-authored SVG under a strict style contract, for faithful subject-specific diagrams or intuition-building metaphors that structured blocks cannot express. Highest variance, highest ceiling; governed by the visual doctrine; demoted to [LATER] if it can't be made reliable. |
| `quiz` | practice | Retrieval: multiple_choice / true_false / fill_blank / **`open` [NEW]** (student answers in chat; agent evaluates conversationally — the generation effect). |
| `predict_reveal` | practice | Pretesting: predict before the explanation. |
| `worked_example` | practice | Subgoal-labeled procedure walkthroughs. |
| `misconception` | repair | Refutational: wrong → why wrong → correct. |
| `analogy` | connect | Structure-mapped analogy with explicit breaking point. |
| `plan` **[NEW]** | product | The Plan artifact as a first-class interactive block (items, statuses, links). Required by section 1: plans are drafted live on canvas. |

**Killed:** v1's `interactive` family (4 sub-widgets + expression sandbox) → [LATER]; contract B + conversation covers much of its job ("what if X?" → agent updates the chart).

**The visual doctrine (written in step 3, sibling of the teaching doctrine):** (1) *when* each visual block lands — dual coding, and route by the representation the explanation needs: generic relationships → `flow`; conventional subject notation or geometry that `flow` cannot preserve → `illustration`; intuition may use an `illustration` metaphor; quantities → `chart`; contrast → `comparison`. (2) *how* to draw — SVG style contract (theme tokens, viewBox rules, complexity budgets, layout math), living in the illustrator sub-agent's prompt. **The exact craft rules are preserved in Appendix A** — they are the seed of that prompt.

**Interaction events:** `quiz`, `predict_reveal`, and `plan` report user interactions back to the agent (canvas-talks-back contract above) and feed learner memory.

## 3. Agent architecture

**Closed 2026-07-18.** Two independent designs converged on the same cast; the resulting architecture was ratified here.

### Governing rules

1. **One voice.** The Tutor alone owns chat. Composer-authored educational canvas prose may address the learner; specialists accept bounded briefs and return typed artifacts, keep no conversation history, never send chat responses, and cannot mutate unrelated state.
2. **Models propose; application services validate and commit.** Tools call domain services; agents never receive DB sessions or generic CRUD. Postgres is the single source of truth for Studies, Topics, Plans, Sources, memory, and canvas state.
3. **Streaming is a persistence protocol, not a presentation trick.** Every canvas change is a validated, transactional, versioned patch, committed *before* its SSE event is emitted; the client applies patches idempotently; reconnects replay from an event log (Last-Event-ID).
4. **The model window is a projection**, rebuilt each turn from Postgres — never an accumulation of raw history.

### The cast

| Agent | Owns | Prompt budget | Notes |
| --- | --- | --- | --- |
| **Tutor** (orchestrator; sole conversation owner) | Interpreting the learner, chat, deciding teach/plan/revise/practice moves, quick blocks, memory writes, delegation | ~1.5–2k tokens: persona + invariants + lesson rule + ~600–900-token operational teaching heuristics + block routing + tool policy | Stateless `Agent` instance; per-Study state arrives via injection. Toolsets dynamically restricted by study state (standalone study sees no Topic tools; no Source → no source tools). |
| **Composer** (lesson author) | Coherent teaching segments: block selection, sequencing, the actual educational language, source grounding | ~6–8k static: 4.5–6k teaching-doctrine projection + 1–1.5k block-choice/sequencing guidance; + ~5–8k block schemas (cached static prefix — only the Composer pays it) | Authors **segments of 3–8 blocks** per assignment, ≤3 blocks per patch, streamed directly to canvas. Returns structured `CompositionReport`, not prose. **Rejected: per-block workers** (v1 pattern — kills narrative coherence, multiplies calls/failures) and one-giant-agent (doctrine + 19 schemas + SVG rules destroy instruction salience). |
| **Planner** (curriculum specialist) | Goal decomposition, prerequisite ordering, scope, item objectives, source-to-item mapping, revision with stable item identity | ~3–4k: v1's proven planning heuristics/algorithm | No tools. Returns validated `PlanDraft`; app persists versions and projects the `plan` block. Optimistic `expected_version` prevents stale overwrites. |
| **Illustrator** (SVG specialist) | One validated SVG drawing per brief | ~1.8–2.8k: Appendix A + theme tokens + allowed SVG subset + hard budgets + mandatory-fallback rule | No tools. Returns `SvgArtifact`; app-owned sanitizer/validator, ≤2 correction retries, then **visible** fallback swap. Runs async behind a placeholder block. |

**Model-assisted infrastructure (deliberately not agents):** the **Compactor** (study-thread summarization; see context management) and the **SourceDigest builder** (one-page overview of large decks). Plain model calls, no tools, no autonomy, no product identity.

### Doctrine placement

The 7.3k-word teaching doctrine is the **canonical policy source**, kept as versioned, tagged rules (e.g. `PED-CLT-03`); runtime prompts are **compiled role projections** of it (tiers above). The full doctrine also serves as the offline eval rubric — tests can prove the compression preserved the pedagogy. The visual doctrine (Appendix A) is the Illustrator's projection; the Composer carries only the routing rule: prefer a structured block when it preserves the subject faithfully, and use `illustration` when conventional subject notation or geometry is essential or a metaphor best conveys intuition.

### Tool surface

**Tutor:**
- `quick_block(block) -> BlockReceipt` — direct authoring, whitelist: `text`, `callout`, `formula`, `code`, `table`, `quiz`, `key_points`. **Hard cap ≤2 quick blocks per turn, validator-enforced** — anti-laziness is structural, not prompted: a lesson cannot be faked two blocks at a time, so teaching intent is forced through the Composer. Pedagogy arcs (`worked_example`, `misconception`, `analogy`, `predict_reveal`) and visuals are never quick. Prompt rule: "quick blocks are punctuation, not lessons." [LATER] eval metric: delegation rate on teaching intents. *(user call 2026-07-18)*
- `compose_canvas(brief: TeachingBrief, placement=Append) -> CompositionReport` — delegates to Composer; blocks stream to client before the report returns. Brief: the current segment objective, depth, constraints, application-supplied full current assignment and accepted plan constraints, focus blocks, source policy. A completed report proves segment delivery, not whole-item coverage.
- `revise_canvas(block_ids, instruction) -> CompositionReport` — id-preserving revision via Composer.
- `inspect_canvas(block_ids≤10) -> [CanvasBlockView]` — full payloads on demand when the digest isn't enough.
- `draft_plan(goal, constraints, source_ids) / revise_plan(plan_id, expected_version, feedback) -> PlanDraftReceipt` — Planner delegation; plan block appears as `drafting` then swaps to the validated version; revisions preserve item identity, UI can diff.
- `create_topic(...)` — the zero-Plan Topic case; explicit intent required.
- `adopt_plan(plan_id, expected_version, topic, current_study_item_id?, ...) -> AdoptionReceipt` — atomic: create/select Topic, promote exact plan version, adopt current Study, optional item mapping + coverage init, promote Sources. **No `auto_start` parameter exists**; cannot invoke the Composer; validator requires explicit user acceptance in the current turn (a model-supplied boolean is not evidence). *(the lesson rule, structurally enforced)*
- `start_lesson(plan_item_id?) -> LessonLaunch` — resolves next/requested item, **always creates a fresh Study**, returns its route. Never repurposes the current conversation.
- `mark_coverage(plan_item_id, state, evidence)` — `covered` means the objective was taught, not mastery proven; quiz failures become notes, never silent coverage resets.
- `remember_note(scope: user|topic, kind, concept_key, observation, basis)` / `resolve_note(note_ref, reason)` — the Tutor sees deterministic per-run references (`U1`, `T1`), while the application resolves durable note ids internally; see memory. Memory work is visible in the run's inline tool activity; `memory.updated` remains the durable state event and does not create a toast.
- `search_source(query, ...) / read_source_pages(source_id, pages≤8)` — only when Sources are attached; `attach_source_to_topic(source_id)` requires explicit intent.

**Composer:** `inspect_canvas` (scoped), `apply_canvas_patch(operations≤3 blocks) -> PatchReceipt` (`Append | InsertAfter(block_id) | Replace(block_id)`; service validates payloads + source refs, assigns/preserves ids, commits transactionally, bumps canvas version, emits after commit), `queue_illustration(request incl. mandatory pre-authored fallback) -> placeholder immediately`, source tools when grounded.

**Planner / Illustrator:** no tools; typed artifacts in, typed artifacts out.

**Deterministic app commands (never agent tools):** source upload/ingest, block interaction submission, plan-accept button, start-lesson button, SSE subscribe/reconnect. **Buttons never need a model**; typed intent reaches the same domain services through Tutor tools.

### Context management

The Tutor projection carries the static prompt and active tool schemas, current state envelope (topic goal, accepted plan constraints + full current assignment, selected memory, source manifest), canvas digest, the current structured study summary, every post-summary Tutor turn, a pinned block payload when present, and this turn's bounded retrieved excerpts. **Never in the window:** full canvas JSON, other Studies' transcripts or summaries, specialist transcripts, stale raw tool results.

- **Canvas digest:** per-block descriptors (id, type, revision, status, section, deterministic semantic label). Beyond ~60 blocks, older stable regions collapse into section digests ("blocks 03–18: prerequisites + worked example"); the latest 10–12 stay individually described; `inspect_canvas` fetches full payloads.
- **Auto-compaction *(user call 2026-07-18)*:** episodic, Claude-Code-style. After a successful Tutor run, the maximum positive `input_tokens` across that run's persisted Pydantic AI `ModelResponse.usage` values is compared with the configurable per-request Tutor context threshold (default 200,000). At or above the threshold, the Compactor (one specialized model call, no tools) rewrites every terminal run after the previous summary pointer through the triggering run into a structured `StudyThreadSummary` (answered questions, seen explanations/analogies, demonstrated understanding + misconceptions, open loops, still-relevant block ids), then advances the pointer through that run. The next Tutor projection contains the summary and no older raw run. Missing positive request usage emits a privacy-safe operational error and defers compaction without failing completed teaching; aggregate application `Run.usage` never triggers it. The DB transcript is untouched — invariant 6 exact-restore is UI-level; only the model's projection shrinks. A live `study.compacted` event inserts the restrained inline marker “Earlier conversation summarized.” after the conversation it folded; the marker is deliberately not restored after reload. The threshold is a *budget* decision and a post-request checkpoint, not a hard request ceiling or a capability limit, and is never coupled to any particular model's context size. [LATER]: user-triggered `/compact`.

### Memory

**Two scopes, one machinery** — structured upserted rows (Sol's design, ratified 2026-07-18), one table with a scope column:

- **User memory (global) [MVP — promoted from LATER]:** topic-independent facts — explanation preferences, general background/prior expertise, language, pacing. Injected into **every** Study including standalone ones (a random "explain X" session still knows you). Cap ~10 injected.
- **Topic memory:** coverage (structured, UI-rendered) + concept-anchored notes (`struggle`, `misconception`, `clicked`, `prior_knowledge`, `goal_constraint`, keyed by `concept_key`). Cap ~12 injected / ~100 active; deterministic ranking (current-concept relevance → unresolved struggles → preferences → recency).
- **The scope razor** (Tutor applies at write time): *would this note still be true and useful in a completely different topic?* Yes → user scope; no → topic scope.
- Shape: `{scope, concept_key, kind, observation, basis: stated|inferred, status, evidence_refs}`; upsert by `(scope_id, concept_key, kind)` — bounded by construction; resolve/supersede, don't delete. Not stored: correct clicks, moods, praise, facts coverage already holds.
- Write path: Tutor tools, opportunistic (invariant 4); every mutation is visible in the run's inline tool activity. The durable event retains its undo token for the command API, but the Study UI does not open a memory toast. Coverage: starting a linked lesson deterministically marks `in_progress`; `covered` is a Tutor judgment with evidence. LLM memory consolidation: [LATER] — structured upsert + deterministic ranking suffice for one user.

### Injection contract (final)

| Context | Standalone Study | Study in a Topic |
| --- | --- | --- |
| Tutor system prompt | ✓ | ✓ |
| User memory (global) | ✓ | ✓ |
| Source manifest (if attached) | ✓ | ✓ (Study + Topic sources) |
| Canvas digest | ✓ | ✓ |
| Topic goal + plan outline + accepted constraints + **full current assignment** + neighbors + coverage | — | ✓ |
| Selected topic notes | — | ✓ |
| Other Studies' transcripts/summaries | never | never |

### Interaction events

Events carry `{event_id, study_id, block_id, block_revision, kind, payload}` — `event_id` for idempotency, `block_revision` so an answer to a replaced quiz can't misapply. Events persist permanently in an `interaction_events` table (the attempt record); queued ones are simply the rows with `consumed_at IS NULL`, consumed into the next state envelope (never synthetic user messages). *(naming aligned with §4, 2026-07-18)*

| Interaction | State | Agent delivery | Why |
| --- | --- | --- | --- |
| Correct closed quiz | persist attempt; UI reveals stored explanation | queued | UI already gave feedback; an unsolicited "correct!" turn is cost + noise |
| **Incorrect** closed quiz | persist; reveal explanation | **immediate turn when idle; if composing, cancel after current batch, enqueue urgent** | a wrong answer is a repair opportunity that should change what gets authored next |
| Open quiz | answered in chat | normal user turn | evaluation is semantic and conversational |
| Predict-reveal flip | persist revealed state | state-only, queued | a flip doesn't reveal what the learner predicted |
| Plan accept (button) | **deterministic adoption transaction immediately** | queued info event | buttons don't need models; UI confirms |
| Plan accept (typed) | Tutor calls `adopt_plan` same turn | immediate | typing reaches the same domain command |
| Start lesson (button or typed) | new Study created | immediate first turn **in the new Study** | the lesson rule |

### Plan flow (end to end)

Draft: Tutor gathers only meaningful constraints → `draft_plan` → Planner returns `PlanDraft` (stable item keys, objectives, prerequisites, source page ranges) → app persists v1 → `plan` block appears (`drafting` → validated). Revise: conversational feedback → `revise_plan(expected_version)` → unchanged items keep ids; same block id swaps content; UI can highlight the diff. Adopt: atomic, no auto-start, explicit-acceptance-validated (see tool surface). Post-adoption: user-authorized exact changes apply immediately; agent-proposed revisions stay proposals until accepted; coverage survives item-identity-preserving revisions; destructive changes show consequences before applying.

### Slides in the conversational flow

- Parsing is **code, not an agent** (v1 parser survives: python-pptx / PyMuPDF → `SourcePage` rows + assets; status events until `ready`/`failed`; the Tutor never claims deck knowledge before `ready`).
- **MVP path = the simple model:** modest attached Sources share one bounded Planner/Composer grounding pack in upload order — v1-style, no retrieval machinery or per-file budget.
- Semester-scale corpora only: one-time SourceDigest (model call) + Postgres full-text search over pages + `read_source_pages` are [LATER]. **No embeddings in MVP**; add semantic retrieval only when an eval demonstrates misses.
- Grounding policy is conversationally inferred, never a mode (invariant 2): source-derived blocks carry `source_refs`; supplemental general knowledge is marked as such; strict slides-only honored on request.

### The riskiest seam (build-order input for step 7)

Not the Tutor prompt — the **streaming Composer coupled to the durable canvas** (model uncertainty × validation × transactional persistence × SSE replay × interaction races). Prototype this seam **first**, before widget breadth: emit only complete validated blocks, ≤3 per patch, one active composition per Study, commit-before-emit, ordered event log, disconnect/replay + cancellation tests. **Illustration ships day one** *(user call 2026-07-18 — the wow block)*: de-risked by the placeholder + mandatory-fallback + visible-degradation contract and by routing intelligence as a first-class engineering focus — never by hiding it behind a flag.

## 4. Backend spec

**Closed 2026-07-18.** Drafted, hardened through schema and adversarial review, then ratified. Contentious calls are marked **⚑**. Everything implements §3's governing rules; where a detail *refines* a §3 statement, it says so.

### 4.1 Shape

One FastAPI app, domain-first packages — v1's proven layout, which is also the jacques-api mapping at the level we stole it: routers → services → Postgres, agents in their own package reaching services only through tools.

```
backend/app/
  core/       config (pydantic-settings), database, exceptions, study event bus, logfire
  agents/     tutor/ composer/ planner/ illustrator/  + compactor.py + doctrine/
  canvas/     block schemas (discriminated union), the patch engine, validators
  studies/    Study CRUD, restore payload, the context-projection builder
  runs/       run loop, runs + run_events models, SSE endpoint, signal consumption
  topics/     Topic CRUD + dashboard payload
  plans/      plans/versions/items, the adoption transaction
  memory/     learner notes (both scopes), undo
  sources/    upload, parser (v1's survives), pages, local asset storage
```

- `agents/doctrine/` holds the canonical tagged rules (`PED-*`, `VIS-*`) **and** the compiled role projections as code-reviewed artifacts — prompts are build artifacts with tests asserting which tags survived compression, not runtime string soup.
- Layer rules carry from v1: routers = HTTP only; services = business logic + direct `AsyncSession`; domain exceptions from `core`. One amendment: `get_db` auto-commit applies to plain HTTP routes only — the run loop owns its own sessions (§4.5), because commit-before-emit means many short transactions per run, never one long one.

### 4.2 Data model

**Revised 2026-07-18 after a dedicated access-pattern schema review** (triggered by user; reviewed against a practitioner checklist — indexes, constraints, types, deletes, naming, tenancy). Two defects in the first draft were caught and fixed here: the learner-notes unique constraint silently not applying to user-scope rows (Postgres treats NULLs as distinct), and position insert-shifts transiently violating their own unique constraint (fixed with a deferrable constraint).

Postgres 16 (docker-compose survives), SQLAlchemy 2.0 async, Alembic from migration 0001.

#### Conventions (apply everywhere, stated once)

- **Types:** native `uuid` PKs (v4 — fine at this scale), `timestamptz` always (never naive timestamps), `text` never `varchar(n)` (length limits live in Pydantic), enums as `text + CHECK` (easier migrations than native enums; v1 pattern), `bigint` for byte counts.
- **The normalization boundary is the access pattern:** anything we query, index, or constrain becomes a column (identity, position, revision, status, type, label, refs); anything we only render stays `jsonb` (block payloads, plan snapshots, model messages). JSONB internals are never query targets.
- **Naming:** snake_case, plural tables, `*_id` FKs, `*_at` timestamps. `created_at` on every table; `updated_at` only where rows mutate.
- **Canonical enum sets (ratified 2026-07-19, driver ruling — the single source for CHECK constraints where the tables don't already state values inline):** `canvas_blocks.type` = the §2 widget catalog exactly (`heading, text, callout, key_points, table, comparison, timeline, chart, formula, code, image, flow, illustration, quiz, predict_reveal, worked_example, misconception, analogy, plan`); `sources.status` = `uploaded | parsing | ready | failed`; `plan_item_coverage.state` = `not_started | in_progress | covered`; `learner_notes.kind` = `struggle | misconception | clicked | prior_knowledge | goal_constraint | preference` (`preference` carries §3's user-scope facts: explanation style, pacing, language); `learner_notes.status` = `active | resolved | superseded`; `learner_notes.basis` = `stated | inferred`.
- **FKs always declared and always indexed** (Postgres does not auto-index FK columns). `ON DELETE` explicit everywhere: `CASCADE` for true children (messages/blocks/runs/events → study; pages/assets → source; items/versions → plan), `SET NULL` for provenance links (`plans.origin_study_id`, `canvas_blocks.created_by_run_id`, `studies.plan_item_id`), `RESTRICT` where destruction must be deliberate.
- **Users from day one, auth later ⚑ (flipped from "no users table" during the review):** a `users` table (no credentials) + `user_id NOT NULL` on the four **root aggregates** — `topics`, `studies`, `sources`, `learner_notes`; children derive ownership through their root. The local user row is get-or-created at startup; a `current_user` dependency returns it until auth lands. Rationale: the schema retrofit would be easy later, but *unscoped service code* would not — ownership scoping lives in service-layer base queries from day one, so the [LATER] public deploy is an auth feature, not a WHERE-clause audit.

#### Tables (columns abridged to the ones that carry decisions)

| Table | Key columns / decisions |
| --- | --- |
| `users` | `id, created_at` — identity anchor only until auth [LATER] |
| `topics` | `user_id, name, goal, deleted_at?`, timestamps |
| `studies` | `user_id, topic_id?, plan_item_id?` (the lesson assignment), `title, language, canvas_version int, thread_summary jsonb?, summary_through_run_seq?, last_activity_at, deleted_at?, client_request_id uuid?` *(partial unique WHERE NOT NULL — the idempotency key for every study-creating command; added by ruling 2026-07-19, migration 0002)* |
| `study_messages` | the UI transcript (invariant 6's exact restore): `study_id, seq, run_id, role user\|assistant, content, pinned_block_id?, source_ids uuid[]` (accepted learner-message attachments; legacy messages default to empty) |
| `runs` | one agent turn: `study_id, run_seq` (**per-study monotonic, allocated under the study lock — UUIDs don't order; audit I4**), `trigger message\|interaction\|lesson_start\|source_ready, status queued\|running\|cancel_requested\|completed\|failed\|cancelled, client_message_id?` (idempotent POST retries), `model_messages jsonb + schema_version` (fallback: rebuild reduced history from `study_messages` if a framework upgrade makes old runs unreadable — audit M4), `usage jsonb, error_code?, error_detail?, started_at?, completed_at?` |
| `run_events` | the replayable event log, append-only: `id bigserial` (internal PK only), `study_id, event_seq` (**per-study, commit-ordered: allocated under the study row lock inside the mutating transaction — global serials are assigned before commit and do NOT reflect commit order; audit C2**), `run_id?, kind, payload jsonb`. SSE id = `event_seq` |
| `canvas_blocks` | **one row per block** ⚑ (stable identity + revisions + per-block events demand rows): `study_id, position int, type, revision int, status active\|pending\|degraded\|failed, semantic_label, payload jsonb, source_refs jsonb?, degraded_from?, created_by_run_id?` |
| `plans` | `origin_study_id?, topic_id?` (set on adoption), `status draft\|accepted, latest_version, accepted_version?, canvas_block_id?`. Composite FK `(id, accepted_version) → plan_versions(plan_id, version)` |
| `plan_versions` | **immutable content — one snapshot per version** (ordered items with durable item ids, titles, objectives, prereqs, page ranges). Readers pick their pointer: dashboard + lesson injection read `accepted_version`; the planning Study's canvas reads `latest_version`. *(Revised per audit C6: the earlier mutable-items design leaked unaccepted revisions into the dashboard and injection — proposals must stay proposals.)* |
| `plan_items` | **identity only** (coverage FKs this): `plan_id, item_key, retired_at?`. No content, no position — those live in the snapshots; identity survives revisions, which is all coverage needs |
| `plan_item_coverage` | `plan_item_id pk, state, evidence_summary, evidence_study_id?, updated_at` — one current row per item |
| `learner_notes` | both scopes, one machinery (§3): `user_id, scope user\|topic, topic_id?, concept_key, kind, observation, basis, status, evidence_refs, last_observed_at` |
| `interaction_events` | permanent attempt record, idempotent: `event_id pk` (client-generated), `study_id, block_id, block_revision, kind, payload, delivery queued\|immediate, claimed_by_run_id?, claimed_at?, consumed_at?, occurred_at`. §3's pending queue = unconsumed rows. Delivery is **at-least-once (audit I6):** a run *claims* signals, they count as consumed only when that run completes, and claims release if it fails — consume-then-crash must never eat a repair signal. Startup rescans unclaimed urgent events |
| `illustration_jobs` | async placeholder fill, deliberately illustration-specific — no generic job framework (audit simplification): `study_id, block_id, expected_block_revision` (a stale job must not clobber a newer revision), `status queued\|running\|succeeded\|failed\|interrupted, request jsonb, attempts, error_code?, started_at?, completed_at?` |
| `sources` | `user_id, study_id?, topic_id?, filename, storage_key` (**the original upload is persisted** — assets alone can't reparse or recover it; audit I5), `mime, bytes, content_hash, status, error_code?, page_count, token_count, deleted_at?` |
| `source_pages` | `source_id, number, title?, text, notes?, token_count`; unique `(source_id, number)`. FTS (tsvector + GIN) deferred **wholesale** to the big-source milestone [LATER] — trivial to add at local data scale *(flipped from "column day one" per audit simplification)* |
| `source_assets` | `source_id, page_number, idx, path, mime`; unique `(source_id, page_number, idx)` |
| `patch_receipts` | patch-command idempotency (§4.3): `command_id pk, study_id, receipt jsonb` — a retried command returns its stored receipt instead of double-committing |

- **The transcript is stored twice ⚑ (ratified 2026-07-18 — cheap and standard):** `study_messages` is the stable UI transcript; `runs.model_messages` is the framework-format log so recent turns splice into the projection with tool-call/result pairs intact. Text-scale duplication (~1MB for a 200-turn study), same transaction, each canonical for exactly one consumer — and it decouples exact-restore from Pydantic AI's serialization format across upgrades. Persisted tool results are size-bounded (large grounding excerpts truncated in storage — audit M4) so `model_messages` stays text-scale.
- **`semantic_label` is deliberate denormalization:** computed deterministically at patch time (title / question / heading / content prefix per §3), so the every-turn canvas digest reads narrow columns and never touches payloads. Sync strategy: same row, same transaction.
- **No block-payload history table:** `run_events` already retains every committed patch payload — the audit trail comes free with replay.
- **Block ordering ⚑:** integer `position`; an insert shifts later rows inside its transaction. Inserts are rare (append is the teaching motion); fractional indexing isn't worth it. The uniqueness must be a **`DEFERRABLE` constraint** (checked at commit) because the shift update transiently collides mid-statement.

#### Integrity — business rules the database enforces, not the prompt

| Rule | Mechanism |
| --- | --- |
| One active run per study | partial unique `runs(study_id) WHERE status='running'` |
| One accepted Plan per Topic (§1: "optional Plan", singular) | partial unique `plans(topic_id) WHERE status='accepted'` |
| Memory upsert identity, NULL-safe (the caught defect: a plain unique never applies to user-scope rows — Postgres treats NULLs as distinct) | partial uniques: `learner_notes(user_id, concept_key, kind) WHERE scope='user'` and `(topic_id, concept_key, kind) WHERE scope='topic'`; plus `CHECK ((scope='user') = (topic_id IS NULL))` |
| Stable block order under insert-shift | `UNIQUE (study_id, position) DEFERRABLE` |
| One closed attempt per block revision (first attempt is the record) | partial unique `interaction_events(block_id, block_revision) WHERE kind IN ('quiz_answer','predict_reveal_flip')`; `event_id` PK already dedupes retries of the same submission |
| A Source has exactly one owner | `CHECK (num_nonnulls(study_id, topic_id) = 1)` |
| Accepted Plans have a home | `CHECK (status <> 'accepted' OR topic_id IS NOT NULL)` |
| Item identity per plan | unique `plan_items(plan_id, item_key)`; unique `plan_versions(plan_id, version)` |
| Cross-root ownership can't diverge (audit I5: a Study must never point at another user's Topic) | composite FKs — `studies(topic_id, user_id) → topics(id, user_id)`, same shape for `sources` and topic-scope `learner_notes` (parents carry a unique `(id, user_id)`) |
| Streams are commit-ordered per study | unique `run_events(study_id, event_seq)`; unique `runs(study_id, run_seq)` — both allocated under the study row lock |
| An accepted version actually exists | composite FK `plans(id, accepted_version) → plan_versions(plan_id, version)` |
| Page / asset identity | unique `source_pages(source_id, number)`; unique `source_assets(source_id, page_number, idx)` |
| Every enum column | `CHECK` constraint |

#### Index plan — every index tied to a named query, nothing speculative

Hot write-path tables (`run_events`, `canvas_blocks`) carry ≤2 secondary indexes each, so write amplification stays boring.

| Query (owner) | Index |
| --- | --- |
| Study restore: transcript in order | unique `study_messages(study_id, seq)` |
| Study restore + every-turn digest: blocks in order | unique `canvas_blocks(study_id, position)` |
| SSE replay: events after the client cursor | unique `run_events(study_id, event_seq)` |
| Projection: recent runs to splice | `runs(study_id, run_seq DESC)` |
| Projection: pending signals | partial `interaction_events(study_id) WHERE consumed_at IS NULL` |
| Projection: active memory | partial `learner_notes(user_id) WHERE scope='user' AND status='active'`; `learner_notes(topic_id, status)` |
| Library: standalone studies by recency | partial `studies(user_id, last_activity_at DESC) WHERE topic_id IS NULL AND deleted_at IS NULL` |
| Topic dashboard: studies in topic | partial `studies(topic_id, last_activity_at DESC) WHERE deleted_at IS NULL` |
| Topic dashboard: plan outline | none — it reads the accepted `plan_versions` snapshot by PK |
| Plan item → linked studies | `studies(plan_item_id)` |
| Startup sweep + active jobs | partial `illustration_jobs(study_id) WHERE status IN ('queued','running')` |

Plus plain FK indexes wherever a table's FK isn't already the leading column of one of the above.

#### Deletion & retention

- **User-facing delete is soft** (`deleted_at` on topics/studies/sources — the product previously had no deletion story; hard delete would contradict our own no-silent-destruction rule). Library/dashboard queries filter on it (their indexes are partial on it). Hard purge = an explicit [LATER] maintenance command that leans on the CASCADEs.
- **Append-only audit:** `runs`, `run_events`, `interaction_events` are never user-deleted — history is the product.
- **Prunable without product loss [LATER], by design:** `runs.model_messages` older than `summary_through_run_seq` (the thread summary replaced them; the UI transcript lives in `study_messages`), and `run_events` below the replay horizon (`GET /studies/{id}` restore is always correct by construction). MVP keeps everything — single user, text scale.

#### Query discipline

- Query counts are **bounded and independent of row count** — explicit read-model queries, no lazy ORM loads, endpoint perf tests assert the bound. (Fixed numeric ceilings dropped per audit M1: the exact-restore read model made "restore = 3 queries" false anyway.) **No per-row queries anywhere — an N+1 is a review-blocking defect, not a style issue.**
- When the §6.4 SQLAlchemy opt-in is enabled, Logfire records every query as a span; slow-query review remains an explicit observability item.

### 4.3 The patch engine (the riskiest seam, in code terms)

**Hardened per audit C4:** the first draft had no concurrency or idempotency contract — concurrent patches could race the version, a stale illustration job could clobber a revised block, and a retried Composer tool call could double-append. A patch is now an explicit, idempotent, conditional **command**; `canvas/service.py` remains the **only writer** of `canvas_blocks`.

```text
PatchCommand {
  command_id,               # idempotency — a retried command returns its stored receipt (patch_receipts)
  study_id, run_id?, origin,
  expected_canvas_version,  # optimistic concurrency — stale ⇒ rejected, caller re-inspects
  operations[ Append{blocks} | InsertAfter{block_id, expected_revision, blocks} | Replace{block_id, expected_revision, block} ]
}
```

`apply_patch(command)`:

1. Validate every payload against the discriminated block union (Pydantic v2) + source refs + origin rules (the quick-block whitelist and ≤2/turn cap live here, per `run_id` — §3's "structural, not prompted").
2. Take the **study row lock** — the single serialization point: it orders patches, allocates `event_seq` and `canvas_version`, and is where cancellation is checked. If `command_id` already has a receipt, return it. Reject a stale `expected_canvas_version` or block revision.
3. One short transaction: assign/preserve ids, bump revisions + `canvas_version`, write rows (+ `semantic_label`), store the receipt, append the `canvas.patch` event row with its `event_seq`.
4. Commit; only then poke the study wake channel. **Commit-before-emit is the function's shape, not a discipline.**

- `origin ∈ {composer, tutor_quick, job, plan_projection}` — service-originated patches (illustration swap, plan block `drafting`→validated) go through the same door. Illustration completion must additionally match its `job_id` + a `pending` placeholder at `expected_block_revision` — a stale job cannot clobber a block revised in the meantime.
- **Cancellation is durable (audit C4):** `runs.status = 'cancel_requested'` in Postgres; the in-memory token is only acceleration. "Cancel after the current batch" is defined by the lock: a patch that acquired the study lock before the cancel request may finish; one acquiring it after is rejected.

### 4.4 Streaming protocol

**Hardened per audit C1–C3:** the first draft's cursor story had three correctness holes — the snapshot→stream handoff could miss or duplicate events, the global serial isn't commit-ordered, and `chat.sync` had no ordering contract. This version closes the protocol.

**One SSE stream per study ⚑** — `GET /studies/{id}/events?after={cursor}`, everything multiplexed with typed kinds (v2 kills v1's three hand-rolled endpoints). The envelope carries `protocol_version`; error payloads carry `{code, message, retryable}`.

**Ordering & cursor rules:**

- The stream position is `event_seq` — per-study, allocated under the study row lock inside the mutating transaction, so it **is** commit order. (A global bigserial is not: values are assigned before commit — audit C2's race would silently drop a slow-committing illustration swap forever.)
- The client applies `event_seq == cursor + 1` only. `≤ cursor` → duplicate, drop. `> cursor + 1` → gap: never apply; replay from the cursor, or on `stream.reset` (cursor below the retention horizon) fetch a fresh snapshot.
- **Snapshot→stream handoff (audit C1):** the restore payload is read in one `REPEATABLE READ` transaction and includes `stream_cursor`; the client opens the stream at `?after={stream_cursor}`. Native `EventSource` cannot send an initial `Last-Event-ID` (an empty start either tails and misses events, or replays from zero and duplicates) — so the client uses a fetch-based SSE client (§5.3) and always connects with an explicit cursor.
- **Server connect sequence:** subscribe to the study's wake channel → replay persisted events `> after` → record the high-water mark → serve wakeups by reading the DB past the mark. **The in-process bus carries only "study S may have new durable events," never authoritative payloads** — a slow client can't exert backpressure on runs, and the crash window between commit and publish heals on the next wakeup or reconnect.

| Event | Payload core | Replayable |
| --- | --- | --- |
| `run.started` / `run.completed` / `run.failed` | run_id, trigger / status / visible error | yes |
| `chat.delta` | run_id, **offset**, text fragment | **no** ⚑ |
| `chat.sync` | run_id, accumulated text, `through_offset` | no (connection-scoped) |
| `chat.message` | committed user/assistant message | yes |
| `canvas.patch` | canvas_version, operations with full payloads | yes |
| `canvas.job` | block_id, status, degraded_from? | yes |
| `interaction.recorded` | interaction-projection delta (audit C5 — answered/revealed state must replay) | yes |
| `plan.updated` | plan_id, version, status | yes |
| `coverage.updated` / `memory.updated` | change + undo token | yes |
| `study.updated` | title etc. | yes |
| `study.compacted` | through_run_seq, stats | yes |
| `source.status` | source_id, status | yes |
| `source.removed` | source_id, scope | yes |
| `topic.updated` | adoption results | yes |
| `stream.reset` / `heartbeat` | — | no |

**Chat text (audit C3) — the one refinement of governing rule 3:** every *canvas* change is a committed, replayable patch, but chat token deltas are presentation, not persistence. Deltas carry per-run monotonic offsets. On (re)connect the server enforces a **sync barrier**: replay durable events → if a run is still active, send one `chat.sync {through_offset}` → only then release buffered live deltas. Reducer rules: a sync replaces partial text for that `run_id` only; deltas covered by `through_offset` are dropped; only contiguous offsets append (a gap requests another sync); a durable `chat.message` clears the partial buffer. **The assistant `study_messages` row, the run's terminal status, and `chat.message`/`run.completed` commit in one transaction** — otherwise restore could show a final answer under a still-active run. If the process dies mid-run, partial text is lost and the run is visibly failed — honest and cheap.

**Crash matrix (the guarantee, stage by stage):** before the patch transaction — nothing visible, run later marked interrupted · mid-transaction — rollback, no event · after commit, before bus wake — replay/snapshot recovers it · after wake, before network send — replay recovers it · after client receipt, before reduce — a reducer error triggers snapshot reconciliation (a thrown handler does not make the stream reconnect by itself).

The blunt fallback is always available and always correct by construction: `GET /studies/{id}` returns the full `StudyRestore` + fresh cursor.

### 4.5 Run loop (Pydantic AI mapping)

- Agents are module-level stateless `Agent` singletons; a per-run deps dataclass carries the study snapshot, service handles, `run_id`, cancellation token, and the event emitter.
- **The projection builder** (`studies/projection.py`) assembles §3's injection contract from Postgres each run: a distinct user-role Study context carries the state envelope; `message_history` = `StudyThreadSummary` + recent runs' `model_messages` spliced as whole turn units (tool-call/result pairs stay intact — the Pydantic AI history caveat).
- Toolset filtering by study state (standalone → no Topic tools; no Source → no source tools) via **per-step filtered toolsets** — Pydantic AI evaluates filters ahead of each step, so availability can change mid-run (right after adoption, or on `source.ready`). *(audit I2)*
- `compose_canvas` = a nested `composer.run(..., usage=ctx.usage, usage_limits=...)` inside the tool — explicitly supported Pydantic AI delegation (audit I2 confirmed we're not fighting the framework), with the mechanics the pattern requires: the Tutor runs via `run_stream_events`/`event_stream_handler` so text parts preceding or accompanying the tool call still stream (chat is otherwise paused while the tool runs); the Composer receives the **application event emitter through deps** (its patches are app events, never forwarded framework events); and `CompositionReport` status/block_ids/failures are **computed from committed patch receipts, never from the model's own claims** (the model may add semantic notes like addressed objectives).
- Runs and jobs execute as detached asyncio tasks (no Celery/Redis — local MVP), with an **owned lifecycle (audit I7):** tasks live in a lifespan-scoped registry (strong refs + exception callbacks — a dropped task must never vanish silently); the app **explicitly enforces a single worker process** (bus and registry are in-process); shutdown requests cancellation, waits a short grace, then persists interrupted states. The startup sweep covers everything: `running` runs → failed-interrupted, `queued`/`running` illustration jobs → re-dispatched idempotently or `interrupted`, stuck `processing` sources → `failed`. All **visible** (v1's silent-orphan lesson). Mid-composition agent state is never resumed — committed patches survive, the rest is marked interrupted.
- **Compaction trigger (revised per audit I3):** the trigger measures what actually grows — the projection builder's own estimate of the recent-turn tail (cheap character-based budget; the first Tutor request's provider-reported input tokens serve as calibration). Whole-run usage was the wrong signal: it's polluted by Composer/Planner delegation and fires only after the oversized request already happened. Compaction runs post-run with headroom to spare, is serialized against new-run creation (a projection can't race the summary write), and always preserves whole tool-call/result pairs (broken pairs are provider-invalid history).
- **Pydantic AI is pinned** to one tested release for the prototype (v1 locks 1.94.0) — the architecture-sensitive dependency doesn't ride an unbounded `>=`. *(audit I2)* *(2026-07-18 correction: v2 is a major ahead of v1's pin and is what we pin, absorbing the renames noted there. §6.1 holds the current pinned version — do not restate it here.)*

### 4.6 HTTP command surface

| Command | Route | Notes |
| --- | --- | --- |
| Create study (Home input) | `POST /studies` (multipart: `message?`, `file?` — at least one required) | creates Study (+Source), starts — or queues, §4.7 — the first run, and **returns the bootstrap `StudyRestore` + stream cursor** (audit I13: the client navigates with state in hand — no snapshot race, one less round trip) |
| Send message | `POST /studies/{id}/messages {content, pinned_block_id?, source_ids?, client_message_id}` | **202 + queued turn (revised per audit I1 — a raw 409 rejected learner speech):** one *executing* run per study stands, but the message persists as a queued turn; mid-composition it requests cancel-after-batch exactly like an urgent quiz signal; the next queued turn promotes when the current run ends. `source_ids` attributes owned, non-deleted Study/Topic sources to this message without changing source ownership. `client_message_id` makes retries idempotent |
| Restore study | `GET /studies/{id}` | the canonical **`StudyRestore` read model (audit C5)** in one `REPEATABLE READ` snapshot: messages with their accepted source labels and removed state · blocks · **interaction projection at current block revisions** (a reloaded answered quiz stays answered — invariant 6 was violated without this) · active/queued run + partial-chat metadata · pending jobs · **action chips derived from durable state, not events** · topic strip · source statuses · `stream_cursor` |
| Study events | `GET /studies/{id}/events?after={cursor}` | §4.4 |
| Submit interaction | `POST /studies/{id}/interactions` | client `event_id` = idempotency; the server ack drives the UI reveal (§5.6); may trigger an immediate run (§3 table) |
| Attach source in-study | `POST /studies/{id}/sources` (multipart) | status via SSE |
| Remove source in-study | `DELETE /studies/{id}/sources/{source_id}` | soft delete + replayable removal event |
| Accept plan (button) | `POST /plans/{id}/accept {version}` | the deterministic adoption transaction; re-POST of the same version returns the receipt |
| Start lesson (button) | `POST /topics/{id}/lessons {plan_item_id?, client_request_id}` | creates the fresh Study, returns route; idempotent (double-click safe) |
| New study in topic | `POST /topics/{id}/studies` | **added per audit I15** — §1's "+ New study" button had no route; also serves the valid zero-Plan Topic |
| Topic dashboard | `GET /topics/{id}` | accepted plan snapshot + coverage + studies |
| Library | `GET /library` | topics + standalone studies |
| Delete / restore | `DELETE /studies/{id}` (topics, sources likewise) + `POST …/restore` | soft delete after inline confirmation; restore remains an API recovery path, with no undo toast or trash UI in MVP |
| Undo memory event | `POST /memory/events/{event_id}/undo` | restores the pre-mutation row captured in the event payload |
| Cancel run | `POST /runs/{id}/cancel` | durable `cancel_requested` (§4.3) |

Buttons hit deterministic routes; typed intent reaches the same domain services through Tutor tools (§3's rule, unchanged). **Every mutating command carries a client idempotency key** (audit I15). HTTP errors use one problem-details shape `{code, message, detail?}` mapped from domain exceptions; stream-side failures follow §4.4's error payload.

### 4.7 Slides pipeline (backend view)

v1's parser survives as `sources/parser/` (python-pptx / PyMuPDF via `to_thread`), now with explicit resource limits (MIME sniffing, page/size caps, parser timeouts — audit I15) → `source_pages` + `source_assets`; **the original upload persists under `storage_key`** (assets alone can't reparse or recover it). **Local disk asset storage ⚑** (`ASSETS_DIR`, served by a FastAPI static route) — **Supabase is dropped**; a local-first MVP must not depend on a cloud bucket.

**Source-first run lifecycle (audit I14 — was unspecified):** when a Study's first message depends on an uploaded Source, the run is created **`queued`**; ingestion runs as a persisted job emitting `source.status`; on `ready` the queued run promotes atomically and builds its projection with the Source; on failure it fails visibly and the learner can continue without the deck. The Tutor never claims deck knowledge before `ready` (§3). Slide-path latency is a separate budget from free-form.

Studies and Topics may own multiple modest Sources. Active Sources share one bounded grounding pack in deterministic upload order; adoption promotes every active planning-Study Source to the Topic. Soft-deleted Sources remain stored but are excluded from restore, model projection, planning, composition, and future lessons. FTS (column + GIN + query tools) and SourceDigest ship together [LATER] for semester-scale corpora; LibreOffice page-render path [LATER].

### 4.8 Config & testing

- pydantic-settings + `.env`: provider keys, model ids, and the per-request Tutor context input-token threshold. The quick-block cap is a code constant — it's a product rule, not configuration.
- Tests: real-Postgres pytest (v1 pattern) + Pydantic AI `FunctionModel` for scripted agent-loop tests and `TestModel` for wiring/tool-availability only (it calls tools procedurally — it cannot validate routing, pedagogy, or latency; audit). §3's seam suite (disconnect/replay, cancellation, idempotent double-apply, gap-then-resync, restart sweep) lives in `tests/seam/` and is written **during** the prototype phase, not after. Latency targets are measured from user submit as p50/p95, warm/cold, free-form/source split — §3's "first token <1s, first block 2–4s" are **warm-path free-form targets, not general SLOs** (audit I13), and they get validated against the real provider, never `TestModel`.
- Dev ergonomics (audit M5): deterministic seed (one Topic + Study), a sample deck fixture, a `FunctionModel` fake-model mode for offline UI work, a DB+assets reset command, and **golden stream fixtures shared by the backend and frontend seam tests**.
- Logfire instruments everything (v1 pattern).

**⚑ Review flags recap:** blocks as rows · users-without-auth day one · transcript stored twice · integer block positions with a deferrable unique · soft deletes · one multiplexed SSE stream · chat deltas not replayed (offset-synced) · Supabase dropped for local disk — all ratified 2026-07-18 and independently endorsed by the Sol audit's "would not change" list. **Post-audit changes folded in 2026-07-18:** per-study commit-ordered `event_seq` · `PatchCommand` idempotency/versioning · `StudyRestore` read model · identity-only plan items + immutable snapshots · message queue instead of 409 · FTS deferred wholesale · fetch-based SSE client + generated TS event types (§5). Compaction now uses persisted per-request Tutor input usage as specified in §3.

## 5. Frontend spec

**Closed 2026-07-18.** Drafted, hardened through adversarial review, then ratified. Same convention: **⚑** marks the debated calls.

### 5.1 Shape

React 19 + Vite + TS + Tailwind v4 + shadcn/ui. v1's conventions carry unchanged (token-only colors, CSS-first responsive, `@/` alias, feature folders, one block renderer per file). Routes mirror the three surfaces exactly: `/` (Home), `/topics/:id`, `/studies/:id` — nothing else. Desktop is the product target; layout must not break on tablet; true mobile is [LATER].

### 5.2 State management ⚑

- **TanStack Query** for request/response server state (library, topic dashboard, study restore) — adopted in v2; v1's hand-rolled fetch was a named pain signal.
- **One stream reducer per open study** for live state: `useReducer` inside a `StudyProvider` holding chat messages, canvas blocks, interaction state, run status, jobs. **Lifecycle contract (audit I8):** a fresh `StudyRestore` is fetched on every study mount and initializes the reducer exactly once, with its stream cursor; background Query refetches never touch reducer state; from then on **SSE events are the only writer**. On `stream.reset`, a sequence gap, or a reducer validation error: close the stream, fetch a fresh snapshot, atomically replace state, reconnect from its cursor. Events that change library/topic data (`topic.updated`, `coverage.updated`, `study.updated`) invalidate the corresponding query keys; command responses are receipts, never a second writer.
- **No global state library ⚑** (no zustand/redux) — the app has exactly one live surface at a time; a provider per study view is the whole story.

### 5.3 The stream layer (the v1 lesson, made structural)

`src/lib/stream/` is the **only** SSE code in the app — v1 hand-rolled SSE parsing three times; that must be structurally impossible in v2:

- `StudyEventStream` — a **fetch-based SSE client** (`@microsoft/fetch-event-source`-class; flipped per audit: native `EventSource` can't send an initial cursor, hides HTTP status, and can't be aborted cleanly): connects with `?after={cursor}`, auto-reconnects from the last applied `event_seq`, heartbeat timeout, `AbortController` cleanup.
- **Event types are generated, not hand-mirrored (flipped per audit I10):** the backend's Pydantic event union publishes its JSON Schema; a CI script emits the TS discriminated union and fails on unexpected drift. An exhaustive switch against a hand-written union can't see events it doesn't know exist — generation closes exactly that hole. `protocol_version` mismatch triggers the snapshot-reset path.
- `applyEvent(state, event)` — a pure reducer applying **only `event_seq === cursor + 1`** (below → duplicate, drop; above → gap → snapshot resync); chat deltas and syncs follow §4.4's offset rules.
- `useStudyStream(studyId)` — the single hook views consume.
- The reducer gets unit tests with recorded event fixtures (replay, double-apply, out-of-order, `chat.sync` after reconnect) — the client half of the backend's seam suite.

### 5.4 Canvas rendering

- `features/study/canvas/`: a `BlockRenderer` registry (type → component), one file per block type. Blocks memoized on `(id, revision)` — a block re-renders only when its revision bumps; patches never re-render the whole canvas. Interaction/view state (answered quiz, revealed prediction) lives in the interaction projection, not the authored payload — renderers subscribe to it separately so answering doesn't fight the revision memo (audit M2).
- Append animates in as blocks stream; insert/replace animate in place (Framer Motion layout).
- Pending / degraded / failed are **first-class visual states**: themed skeleton for an `illustration` placeholder; an honest "couldn't produce the illustration — showing a structured fallback" banner for `degraded` (§A6); failed blocks show an error state, never vanish (v1's silent-degradation lesson, client side).
- Libraries: KaTeX, Shiki, @xyflow/react + dagre survive from v1. `chart` → **Recharts ⚑**, fed **only bounded numeric series — expressions are validated (strict AST allowlist) and sampled into points server-side before persistence** (audit I12: Recharts doesn't evaluate expressions, and v1's client-side expression sandbox stays dead). `illustration` → sanitized SVG injected via `dangerouslySetInnerHTML` with **defense in depth (audit I11):** the hardened §A6 server pipeline + a strict SVG-profile DOMPurify pass in the browser + CSP as depth, not as the sanitizer.
- Block-pinned chat: the dedicated contextual **Ask about this** gutter action → reference chip in the composer → `pinned_block_id` on the message. The block itself is not a click target.

### 5.5 The signature transition & layout

- Study view has **three explicit phases — `loading`, `chat_only`, `split` (audit I9):** a loading shell until restore lands; a snapshot that already has blocks mounts directly in `split` with `initial={false}` (a reopened study must never replay the signature animation); only the first patch after an empty snapshot triggers `chat_only → split` — chat compresses to the rail, canvas takes the stage (~35/65). Stream subscriptions carry a connection-generation token so React Strict Mode double-mounts can't double-connect.
- Rail resizable by drag up to 50/50; width persisted in `localStorage`.
- Topic strip: collapsed bar (topic · current item · progress). Expands as a **slide-over ⚑** (decision proposed here: a modal steals focus from the lesson; a slide-over keeps the canvas visible) showing the plan outline, "you are here", items linking to their Studies.
- Home: the centered composer (with attach) is primary; the full library lives in the AppShell sidebar, and returning learners get one quiet continuation link to their most recently active Study. Typing → `POST /studies` → navigate.

### 5.6 Interactions

- Quiz / predict-reveal submit `POST .../interactions` with a client-generated `event_id` (uuid4) + `block_revision`. The UI shows a brief pending state and reveals on the server ack — **revised per audit C5: "optimistic is safe" was wrong** (a stale `block_revision` rejection would have already revealed the answer). Answered/revealed state persists in the interaction projection, so a reload restores it (invariant 6); any repair turn arrives as a normal run on the stream.
- Plan block: interactive outline; Accept = the deterministic POST; a simple "what changed" list from consecutive `plan_versions` snapshots — polished added/moved/removed diff highlighting is [LATER] (audit simplification).
- Action chips (Start first lesson…) are **derived from durable state in `StudyRestore`**, with events as notifications only (audit C5: an event-only chip vanishes on reload); the click hits the deterministic route; typing achieves the same thing (§1's affordances-not-modes).
- Feedback: memory tools appear in the inline run trace; a live `study.compacted` event inserts one quiet chronological marker in the transcript rather than a toast or assistant message; run failures stay inline with their trace.

### 5.7 Testing

Vitest + RTL, co-located (v1 convention). The stream reducer's fixture suite is the priority; every block renderer gets the render test the four newest v1 blocks never got.

**⚑ Review flags recap:** TanStack Query in, no global state lib · Recharts for `chart` (server-sampled expressions) · slide-over (not modal) for the topic strip · fetch-based SSE client + generated event types *(both post-audit, 2026-07-18)*.

## 6. Cross-cutting concerns

**Closed 2026-07-18.** Models & cost decided from a live market scan + three named experiments; evals **deferred** with the shape pinned (pydantic-evals when built, pre-ship); observability = Logfire; auth/deploy/abuse tagged out of the MVP.

### 6.1 Models & providers

**Decided 2026-07-18** (July-2026 market scan across DeepSeek, Google, OpenAI, Groq, open-weight hosts, OpenRouter usage data, benchmarks, and Pydantic AI's current support surface — every price traced to a fetched page: `docs/2026-07-18-model-market-scan.json`). Constraint: no Anthropic models (cost). Governing rule — given the v1 scar (provider churn on structured output, mid-flight ports), the deliverable here is **not "the right model": it's a provisional assignment + a cheap swap mechanism + an eval gate that ratifies each assignment.** Every assignment below is one eval run away from changing, by design.

**Swap mechanism:**

- Per-role model config in `core/config.py`: `role → {model string, settings, fallback chain}`, env-overridable. Explicit model ids only (DeepSeek's `deepseek-chat`/`deepseek-reasoner` aliases are removed 2026-07-24 — never depend on aliases).
- **Pydantic AI pinned to 2.36.0** (2026-08-30). Bare `openai:` resolves to the **Responses API**, which is the provider path used for per-chunk tool-call argument streaming. Logfire instrumentation remains on format version 5.
- `FallbackModel(primary, fallback)` per role, respecting its verified sharp edges: run settings pass to fallbacks **as-is**, so cross-provider chains use only the unified `ModelSettings.thinking` (never provider-specific keys); FallbackModel currently ignores `NativeOutput` (pydantic-ai #3104), so structured roles use tool-based output under fallback wrappers.

**Default assignment — all GA models, zero previews** (Gemini 3 Flash Preview was rejected despite $0.50/$3.00: Google's precedent is pulling previews ~2.5 months after a stable successor ships, and 3.5 Flash already shipped):

| Role | Default | Settings | Fallback | Why |
| --- | --- | --- | --- | --- |
| Tutor | `openai:gpt-5.6-luna` ($0.20/$1.20) | thinking `medium` | `google:gemini-3.7-flash` | best measured cheap orchestrator (agentic composite 84.1); strict outputs for quick blocks; cross-provider fallback so an OpenAI incident does not take the product down |
| Composer | `openai:gpt-5.6-luna` | thinking `medium` | `google:gemini-3.7-flash` | constrained decoding (<0.1% schema failure) exactly where the v1 scar lives; the Gemini fallback carries the only *verified* pt-BR signal in the scan |
| Planner | `deepseek:deepseek-v4-flash` ($0.22/$0.66 off-peak, 2× peak) | thinking `high` | `google:gemini-3.7-flash` | reasoning-heavy, rare, latency-tolerant, human-reviewed artifact; keeps a third provider in the hot path so one outage cannot idle Tutor + Composer + Planner at once |
| Illustrator | `deepseek:deepseek-v4-flash` | thinking `high` | `openai:gpt-5.6-luna` | async role contains the quality risk; both chain members are providers we already hold keys for |
| Compactor | `openai:gpt-5.6-luna` | thinking off | `google:gemini-3.5-flash-lite` ($0.30/$2.50) | plain model call, no tools; Luna is now the cheapest strong summarizer per token |
| SourceDigest | `google:gemini-3.5-flash-lite` | thinking off | `openai:gpt-5.6-luna` | cheap, fast, long-context; digest errors propagate silently into teaching, so the eval suite includes a digest-vs-deck golden check |

**Revision 2026-08-19 — roster refresh (Estéfano).** Reasons the July table moved: OpenAI cut Luna ~80% to **$0.20/$1.20**, which makes it the cheapest strong model in the roster and inverts the July cost logic (it now undercuts every Gemini tier, Flash-Lite included). DeepSeek shipped V4-Flash-0731 / V4-Pro-0813, both stronger and both dearer — Flash is judged good enough, so **Pro leaves the roster**. **Z.ai is dropped entirely**: the Illustrator moves to v4-flash with a Luna fallback, trading measured best-in-class SVG for one less provider key and one less account to hold. Reasoning becomes a deliberate standard rather than a per-role guess: **`medium` by default, `high` for the hard roles** (Planner, Illustrator), off only for the two mechanical roles. Fallbacks are for *availability*, not thrift — `gemini-3.7-flash` costs ~3× its primary ($0.75/$3.75 introductory, doubling 2027-01-01) and is chosen because it is a different provider. Verified while writing this: **`gemini-3.6-flash-lite` does not exist** — Google shipped 3.6 Flash alongside 3.5 Flash-Lite, and the Lite tier never got a 3.6 generation, so `gemini-3.5-flash-lite` is the current Lite id. Consequence for the named experiments below: **EXP-2 is void** (no Z.ai key), and EXP-1 now means v4-**flash** on Tutor/Composer, not v4-pro.

Why DeepSeek does not hold Tutor/Composer *by default*: those are the two latency-sensitive, schema-strict roles where product feel dies first, and exactly where its measurements are weakest — v4-flash agentic composite 49.1, v4-pro 59.1 with ~87% first-attempt tool-call success under Pydantic AI (vs Luna's 84.1 plus constrained decoding), pt-BR rated "strong, with light review" (EN/ZH-optimized). Honest market tension: v4-pro has the *highest* agentic-app adoption on OpenRouter (34 apps) — the market loves it for cheap, retry-tolerant background agents, which our interactive validated-patch pipeline is not.

**Named experiments** (Estéfano, 2026-07-18: "makes no sense not to at least try it" — so trying is structural, not a vibe):

- **EXP-1 — the DeepSeek swap (first implementation).** Bring-up happens on the default config so protocol bugs and model weaknesses are never debugged at the same time — that confusion *was* the v1 scar. Immediately after the seam prototype runs green on defaults, swap config to `deepseek-v4-pro` on Tutor (thinking off) and Composer (thinking off/low, strict-beta tool schemas) and study on it for a week. Decision rule — deliberately human, since evals are deferred (§6.3): the Layer-1 measurements hold (schema-valid rate, retry rate, TTFT, cost) *and it feels as good to learn from* → promoted to default, Luna becomes fallback. Pre-verified collisions to watch: strict mode is beta and forbids `minItems`/`maxItems` and requires all object properties required (our ≤3-ops patch cap is validator-enforced anyway — models propose, services commit); tool-based structured output 400s on stale pydantic-ai (#5193 — fixed in our pin); `reasoning_content` must round-trip in tool loops (handled by the pinned profile); peak-hour 2× surcharge windows are UTC 01–04 & 06–10 = 22:00–01:00 & 03:00–07:00 BRT, mostly outside study hours.
- **EXP-2 — GLM-5.2 as Composer/Tutor challenger.** **Void 2026-08-19** — Z.ai left the roster, so nothing in the build holds a GLM key any more. Reviving it means re-adding the provider first.
- **EXP-3 — budget mode**: an all-`v4-flash` config (~$0.06/study, ~12× cheaper) kept permanently runnable behind the eval harness — "is it 85% as good for 8% the price" becomes a measured answer and a post, not a guess.

**⚑ Model-layer risk register:** Gemini 3.x thinking cannot be fully disabled (floor `minimal`) and bills at the output rate — budget effective output, not headline · pydantic-ai's own parity tracking (#5598): Gemini streaming drops thinking parts, and Gemini 3 requires thought signatures across tool turns — **the seam prototype must run the Composer against Gemini before the fallback chain is trusted** · METR found GPT-5.6 games tests at the highest rate it has measured — factuality rests on source grounding + the source-reference-accuracy eval, never on model trust · Anthropic stays excluded on cost; revisiting is one config line.

### 6.2 Cost model & budget

**Decided 2026-07-18.** Reference study (~1.5h): 40 Tutor turns averaging ~18k input tokens at ~80% cache-hit, 6 composed segments (~8k in / ~3k blocks out each), 2 illustrations, 1 compaction (~30k in), amortized planning (0.5 calls) and source digest (0.3 sources). Estimates carry ±50%; the first weeks of `runs.usage` data recalibrate them.

**⚑ Superseded by measurement, 2026-08-19 (Checkpoint A).** The table below is the July estimate and predates both the §6.1 roster refresh and the ~80% Luna price cut; treat it as history. **Real numbers from the first live study turn:** one full teaching turn (6 requests, 3 tool calls, canvas composition) cost **$0.00903** at a **74% cache-hit rate** (45,611 of 61,782 input tokens — close to the 80% this model assumed), which extrapolates to roughly **$0.10–0.40 per reference study** against the ≤$1.00 p50 budget line. Cost is not a constraint on this product at single-user scale, and the budget line is not at risk. Keep recalibrating from `runs.usage`, which now persists a per-run `cost` from genai-prices directly, rather than from the estimates below.

| Config | $/study | Notes |
| --- | --- | --- |
| Default (§6.1 table) | **≈ $0.60** | Tutor ($0.39) + Composer ($0.16) ≈ 90% of the bill — the cached-input and output prices of those two roles decide everything |
| EXP-1 (DeepSeek Tutor+Composer) | ≈ $0.17 | v4-pro cache-read $0.0036/M makes Tutor input nearly free |
| EXP-3 (budget mode) | ≈ $0.06 | |

Monthly at real scale — Estéfano as the user (~20 studies) ≈ **$12/mo**. *(Scope corrected 2026-07-18: this is a portfolio project. Estéfano is the primary and likely only user/tester; showing a few close people is a maybe, never a plan. No user cohort appears in any planning assumption — if someone else ever tries it, the marginal cost is pocket change and that's all that needs saying.)* **Budget line: ≤ $1.00/study p50; investigate anything > $2.** `runs.usage` already persists per-run tokens; the dashboard lands with observability (§6.4).

### 6.3 Quality & evals — [DEFERRED], shape pinned only

**Decided 2026-07-18** (Estéfano: defer — "evals should be seeded from failures; we don't even know on *what* our agent is going to fail yet. Not now."). **Nothing eval-related is built during the MVP build.** This section only pins the shape so that building them later needs zero re-litigating. No contradiction with stop-condition criterion 4: "a harness exists and has been run" is a *ship gate* — it must be true by the time we call v2 done, not before we start building.

**What exists from day one is not evals — it's observability (§6.4):** schema-valid / validator-rejection rate per role · tool-call retry rate · time-to-first-chunk from native Pydantic AI telemetry · time-to-first-block from the run lifecycle plus the first successful canvas-commit event (the §4.8 warm-path p50/p95) · cost per study vs the §6.2 budget line. These measurements cost zero eval energy, and together with a week of real studying they are EXP-1's whole gate.

**The judged layer — built pre-ship, not now.** When it's built: **pydantic-evals** (the family tool — `Dataset`/`Case` with the built-in `LLMJudge` evaluator carrying per-dimension rubrics; Logfire-integrated; datasets serialize to YAML natively). Not a hand-rolled runner. The shape, fixed now:

- **Seeding rule (the philosophy): every case is born from a real transcript or a real failure — no synthetic eval-authoring sessions.** Real use accumulates the golden set (~15–25 cases); once the harness exists, every notable failure becomes a case *before* it gets fixed (the eval is the regression test).
- Initial dimensions (one-paragraph rubrics, no more): **pedagogy** (teaches vs dumps; picks the right move) · **pt-BR quality** (with an explicit pt-BR-not-pt-PT variety check — LLMs measurably drift European) · **source grounding** (nothing invented beyond the deck) · **composition quality** (right blocks, coherent segment, doctrine followed).
- Judge: a model from a *different family* than the one under test (default judge `gemini-3.5-flash`; swap it out when Gemini is the subject) — avoids self-preference bias.
- Parked candidate dimensions from the Sol audit (adopt only when a real failure demands one): scenario coverage across quick-explanation / procedure / misconception-repair / source-grounded / revision / quiz-interruption; cross-block coherence; doctrine-tag preservation.

### 6.4 Observability

**Decided 2026-07-18: Logfire all the way — traces, metrics, logs — mirroring jacques-api's pattern. Simple.**

- One pre-serve bootstrap owns FastAPI, HTTPX, Pydantic AI, and SQLAlchemy instrumentation; the console exporter starts at warning level. FastAPI exports no headers, bodies, parsed endpoint values, send/receive events, or extra spans; HTTPX exports no headers or bodies. Pydantic AI format v5 exports no model request parameters or binary content. Prompt, completion, and tool content stays off by default and requires the explicit `LOGFIRE_PYDANTIC_AI_INCLUDE_CONTENT` opt-in. Application-authored logs never add raw exception messages and retain safe type/frame coordinates instead. Native framework exception messages and stack traces remain available for debugging, so the private Logfire project is sensitive diagnostic data rather than a sanitized analytics sink.
- Pydantic AI keeps its native agent-call identity. Every agent invocation uses the Study UUID as `conversation_id`; the application Run UUID is never substituted for Pydantic AI's `run_id` and no application identifiers are propagated as baggage. `study_id`, an available application `run_id`, and `role` belong on the five durable application lifecycle spans: run execution, source ingestion, illustration job, actual compaction, and startup recovery.
- Native agent/model/tool spans provide token, cost, operation-duration, and time-to-first-chunk telemetry. Time-to-first-block is derived from the run lifecycle and one numeric event emitted only after the first canvas block for that run commits successfully; tool completion alone cannot distinguish a committed patch from a typed rejection when content capture is disabled.
- Dev and prod as separate Logfire environments.
- The slow-query review deferred from §4.2 lands here: `LOGFIRE_SQLALCHEMY_ENABLED` opts the explicit async SQLAlchemy engine into query spans and defaults off; remote export additionally requires `LOGFIRE_TOKEN`. Review queries when they feel slow — not on a schedule.
- No custom observability infra, no self-hosted stack — single-user local product, hosted tracing backend.

### 6.5 Auth, deployment, abuse control — scope tags

*(Drafted 2026-07-18 from decisions already made elsewhere — no new calls in here; veto welcome.)*

- **Auth: [LATER].** §4.2 already gives users-without-auth day one (users table + ownership scoping in service-layer base queries). Real authentication arrives with the public deploy — by §4.2's design that's an auth feature, not a WHERE-clause audit.
- **Deployment: [MVP = local].** Locked decision: local-first, single worker, Postgres in Docker. Public deploy is its own milestone whose timing belongs to §7's build order and stop condition, not here.
- **Abuse control: [LATER, gated on public deploy].** Until strangers can log in, the only thing to abuse is the wallet — the §6.2 budget line + Logfire usage metrics are the MVP-era control. At public deploy: per-user rate limits and daily token caps; upload size/type limits are already enforced by the §4.7 parser.

## 7. MVP cut & stop condition

**Closed 2026-07-18.** The definition round ends here. The implementation is complete; current repository mechanics and code-level standards live in `AGENTS.md`. This specification remains the product authority.

### 7.1 The MVP cut (tag reconciliation)

**In ([MVP] — everything below ships in the build):** the free-form Study loop; Studies/Topics/Plans (§1's object model, all invariants); learner memory in both scopes including the global user scope; multiple modest Sources on the bounded grounding path; the full §2 block catalog including `illustration` (day one, §3) and the `plan` block; block-pinned chat; canvas-talks-back interactions with the §3 delivery semantics; visible auto-compaction; users-without-auth + ownership scoping; soft delete with inline confirmation; the §4 backend and §5 frontend in full; Logfire observability; local single-worker deployment.

**Out ([LATER] — real, but after v2 "done"):** semester-scale Source retrieval + FTS + SourceDigest; the Topic-level practice surface; inline text-selection → explain; user-triggered `/compact`; LLM memory consolidation; the eval harness (§6.3 — deferred, ship-gated); public deploy + auth + abuse controls (§6.5); hard purge/retention pruning; polished plan-diff highlighting; true mobile; a Playwright smoke.

**Out ([NEVER]):** revenue/billing/growth features; modes/branching UI; per-block composer workers; embeddings (until an eval demonstrates retrieval misses — which makes them [LATER]-gated in practice, [NEVER] by default).

### 7.2 Repo mechanics (decided)

Historical phase-zero record: the repo `CLAUDE.md` was rewritten for v2 and `AGENTS.md` was a one-line pointer to it. v1 is preserved as branch `v1` + tag `v1-final`; v2 was built fresh on `master` (new scaffolds; v1 code ported only where this spec says it survives — the slides parser, the frontend conventions and design tokens). One repo keeps the v1→v2 story, which is itself portfolio material.

### 7.3 Implementation status

The v2 architecture and product surfaces described above are implemented on `master`. Future work is governed by the current task, this specification, `AGENTS.md`, and executable tests rather than the retired phase protocol.

### 7.4 Stop condition (final — supersedes §0's draft)

v2 is **done** when:

1. The free-form Study loop works end to end locally at the §0 quality bar, proven by **≥10 real study sessions of Estéfano's own UFSC studying** — the builder is the user, and that counts (2026-07-18 scope correction; no adoption metrics, no user counts, ever).
2. Slides work as an input source in real use (≥1 real deck studied from).
3. **EXP-1 has been run and decided** — the DeepSeek config promoted or reverted, in writing (§6.1).
4. The eval harness exists per §6.3's pinned shape and has been run at least once on cases seeded from real transcripts (the ship gate).
5. The case study + demo video exist and the README is portfolio-grade.

Then **stop**: tag `v2.0`, write it up, move on. Anything further needs a new plan with its own stop condition.

---

## Appendix A — Visual doctrine seed: SVG illustration craft rules

*Captured 2026-07-18 from a working production design doctrine (the guidance behind the diagram tool used in this spec session). These are exact, tested rules — the seed of the illustrator sub-agent's system prompt, to be adapted to Nebula's theme tokens at build time.*

### A1. Routing — when to draw what ("route on the verb, not the noun")

The diagram type follows what the learner is trying to do, not the subject:

- **Structured reference** (`flow`): use the typed node-and-edge block for generic parts, hierarchy, process, or state when it preserves the needed meaning.
- **Faithful subject representation** (`illustration`): use SVG when conventional notation, symbols, or geometry carry meaning the structured blocks cannot express without distortion.
- **Intuition diagram** (`illustration`): use a visual metaphor when spatializing an abstract mechanism is the clearest route to understanding.
- Prefer the simplest typed block that stays faithful. An illustration must earn its higher variance through necessary subject notation, geometry, or intuition.
- **When NOT to draw:** if prose or a simpler block does the job, a diagram is extraneous cognitive load (Cognitive Load Theory). A diagram must earn its render.

### A2. Complexity budget (hard limits)

- When the drawing uses boxes, box subtitles are ≤5 words. Detail goes in prose/conversation, not the box.
- ≤2 color ramps per diagram (+ neutral). If colors encode meaning, add a one-line legend.
- For box-based horizontal tiers: ≤4 boxes at full width (~140px each). Five or more → shrink to ≤110px, wrap to two rows, or split into overview + detail diagrams.
- If the diagram needs a paragraph to explain itself, it's overloaded — split it.

### A3. Layout math (compute before placing)

- **Box width from longest label:** when boxes are used, `width = max(title_chars × 8, subtitle_chars × 7) + 24`. A 100px box holds at most a 10-char subtitle.
- **Box-tier packing:** compute total width BEFORE placing: `n×w + (n−1)×gap` must fit the safe width. Never eyeball it.
- **Trees are sized bottom-up:** when drawing a tree, size the leaf tier first; parent width ≥ sum of children.
- **viewBox is sized after content**, never before. Nothing may extend past its edges.

### A4. Arrows and lines

- Before drawing any line/path, trace its coordinates against every shape already placed. Do not cross an unrelated shape; detour when needed.
- Never place labels on top of arrow lines; offset them beside the segment they describe.
- Arrowheads via `<marker>` defs, not hand-drawn triangles per arrow.

### A5. Theming and text

- **Theme tokens only, never hardcoded colors.** Every color must survive the mental test: "if the background were near-black, is every element still readable?" (dark mode is mandatory).
- Every `<text>` element gets an explicit style class — never inherited/omitted fill.
- Accessibility: `role="img"` + `<title>` + `<desc>` on every SVG.

### A6. Validation pipeline (server-side, non-negotiable)

- Sanitize: no `<script>`, no event handlers, no `<foreignObject>`, no external refs.
- Enforce: viewBox present, size limits, no hardcoded color literals (lint).
- On failure: retry with the validation error fed back to the illustrator. On repeated failure: **degrade visibly** to a `flow` block or prose — never silently ship a broken visual (v1's silent-degradation lesson).
- **Hardening addendum (2026-07-18, audit I11 — a denylist is not enough for inline SVG):** the sanitizer is an **allowlist parser** — XML parsed with DTD/entities/network access disabled; allowlisted elements, attributes, and value classes only; `<style>`, animation, links, `<use>` tricks, inline `style` and URL-valued attributes forbidden; per-block ID namespacing with every internal reference validated; hard caps on bytes, node count, path commands, and nesting. The browser re-sanitizes with a strict SVG-profile DOMPurify pass before injection; CSP is defense in depth, not the sanitizer.
