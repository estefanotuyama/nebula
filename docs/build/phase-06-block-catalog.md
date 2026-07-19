# Phase 6 — Full block catalog & renderers

**Goal:** every §2 block type exists end to end — schema in the union, Composer can author it, a dedicated renderer displays it — with the chart pipeline's server-side safety and the signature transition polished.
**Normative spec sections:** §2 (catalog + decision rules + canvas contract), §5.4 (rendering, libraries, block states), §5.5 (transition polish), §3 (Composer block-choice guidance grows with the union).

## Deliverables

- `canvas/schemas.py` extended to the full union: `table`, `comparison`, `timeline`, `chart`, `formula`, `image`, `flow`, `quiz` (all four kinds incl. `open`), `predict_reveal`, `worked_example`, `misconception`, `analogy`, `plan` (schema + renderer shell; plan *flow* is phase 9), `illustration` (schema + `pending/degraded/failed` states; the job pipeline is phase 10 — no queue tool yet).
- **Chart pipeline (§5.4 / audit I12):** server-side — expressions validated against a strict AST allowlist and sampled into bounded numeric series *before persistence*; Recharts only ever receives points. Rejection is a validation error the Composer sees.
- Composer: block-choice/sequencing guidance extended to the full catalog (§2 decision rules; the §3 routing one-liner — structure→flow, intuition→illustration, quantity→chart, contrast→comparison).
- Frontend renderers, one file per type under `features/study/blocks/` (v1 convention): KaTeX (`formula`), Shiki (`code` already exists — verify), @xyflow/react + dagre (`flow`), Recharts (`chart`), themed skeleton for `illustration` pending, honest degraded banner (§5.4), failed-visible state. Memoization on `(id, revision)`; interaction-dependent visuals read the interaction projection (wired for real in phase 7).
- Framer Motion polish: append/insert/replace animations, the `chat_only → split` signature moment (§5.5, `initial={false}` rules already structural from phase 4).
- New deps (each justified in the commit body): katex, shiki, @xyflow/react, dagre, recharts, framer-motion (motion), dompurify (installed now, used hard in phase 10).

## Out of scope

- Interaction submission/reveal logic (phase 7 — renderers show authored state only). `queue_illustration` and the sanitizer (phase 10). Plan drafting flow (phase 9).

## Definition of done

- [ ] Every block type has: a schema test (valid + ≥1 invalid payload) and a renderer test (renders payload; pending/degraded/failed states for `illustration`).
- [ ] Chart AST allowlist tests: legitimate expressions sample correctly; function calls / attribute access / dunder tricks rejected; oversized series rejected.
- [ ] FunctionModel test: Composer authors a mixed segment (e.g. heading + text + chart) → all validated, committed, streamed.
- [ ] Manual (driver, fake or real): a study showing every block type renders correctly in dark and light themes (seed script or scripted composition — implementer's choice, report it).
- [ ] `make verify` green.

## Verification (phase-specific)

- Diff §2's table against the union — 19 types, exact names, no inventions.
- Read the AST allowlist — allowlist, not denylist.
- Spot-check renderer memoization (a revision bump re-renders; an unrelated patch doesn't).
- Token-only colors in every new renderer (v1 convention carried in CLAUDE.md).
