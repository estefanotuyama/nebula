# Phase 11 — Sources: parser, ingestion, grounding

**Goal:** slides become an input source: upload → parse → whole-deck grounding in planning and composition, with the source-first run lifecycle and honest failure states.
**Normative spec sections:** §4.7 (whole), §3 "Slides in the conversational flow" (grounding policy, tool gating), §4.6 (upload routes), §1 (Source object + slides flows), §4.2 (`sources`/`source_pages`/`source_assets`).

## Deliverables

- `sources/parser/`: **port v1's parser from the `v1` branch** (python-pptx / PyMuPDF via `to_thread`), hardened per §4.7: MIME sniffing, page/size caps, parser timeouts. Original upload persisted under `storage_key`; extracted pages → `source_pages`, images → `source_assets` + local `ASSETS_DIR` served by a static route (no cloud bucket).
- Ingestion as a persisted job on the task registry, emitting `source.status` until `ready`/`failed`; failure is visible and the learner can continue without the deck.
- `POST /studies` multipart path completed (un-stub phase 3's rejection) + `POST /studies/{id}/sources`; one Source per Study/Topic enforced (MVP rule).
- **Source-first run lifecycle (§4.7):** first message depending on an upload → run created `queued`; on `ready` it promotes atomically and builds its projection with the Source; the Tutor never claims deck knowledge before `ready`.
- Grounding: whole-deck pack (≲10–12k tokens) into Planner briefs and Composer grounding (§3); source manifest in the injection contract; `source_refs` on source-derived blocks validated by the patch engine (page numbers must exist); grounding policy conversationally inferred, strict slides-only honored on request.
- Tutor tools: `read_source_pages(source_id, pages≤8)`, `attach_source_to_topic` (explicit intent); **`search_source` is NOT built** (FTS deferred wholesale, §4.2/§4.7 [LATER]).
- Source promotion on adoption verified with real sources (phase 9 wired it).
- Frontend: attach-file on Home input and in-study; source status chip from `source.status`; upload errors per problem-details shape.
- Fixtures: small **synthetic** decks (authored programmatically — python-pptx for the pptx, a minimal generated PDF) checked in for tests (§4.8 dev ergonomics). No real course material in the repo.

## Out of scope

- FTS, SourceDigest, multi-deck/semester Topics, LibreOffice render path — all [LATER]. No embeddings (§3: [NEVER] in MVP).

## Definition of done

- [ ] Parser tests on the fixtures: pages + assets extracted, token counts recorded; oversized/wrong-MIME/timeout paths → typed failures.
- [ ] Lifecycle tests: message+upload → run `queued` → promotes on `ready` (atomically, once); ingestion failure → run fails visibly, next message works deck-free; no Tutor run sees an un-`ready` source in its projection (assert projection content).
- [ ] Grounding tests: deck lands in the Planner brief / Composer pack (FunctionModel asserts); patch with a `source_ref` to a nonexistent page rejected; supplemental-knowledge marking present in composed source-grounded output contract.
- [ ] One-source-per-Study/Topic enforced end to end.
- [ ] Autonomous (`FAKE_MODEL=1`, synthetic deck): attach → `source.status` reaches `ready` → grounded scripted study whose blocks carry valid `source_refs`. The real-deck, real-provider study is deferred to Checkpoint C (BUILD_PLAN), with whatever deck Estéfano picks that day.
- [ ] `make verify` green.

## Verification (phase-specific)

- Diff the parser against `v1` — port, not rewrite; hardening additions only.
- Confirm queued-run promotion is race-safe (promotion + projection build atomicity).
- Grep: no `search_source`, no tsvector, no embedding deps.
