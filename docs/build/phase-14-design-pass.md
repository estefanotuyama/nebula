# Phase 14 — Design pass: app frame, monochrome skin, screen redesigns

**Goal:** the product looks and feels designed — Linear-grade restraint, one coherent frame, no leftover scaffolding UI. Zero behavior changes below the UI layer.
**Normative source: `docs/design/UX.md`** (the design authority for this phase, section-by-section). `NEBULA_V2_SPEC.md` still owns interaction semantics, the stream protocol, and data contracts — this phase must not alter any of them. On any conflict or ambiguity between UX.md and observed behavior, STOP and report; do not improvise.

## Scope boundary (hard)

- **Frontend only**, plus token *values* in `globals.css` and two new frontend dependencies (Fontsource Newsreader, lucide-react — one-line justifications in the commit body, per repo rules).
- **No backend changes. No changes to `lib/stream/` reducer logic, event handling, API client semantics, or routing paths.** The UI layer re-skins and re-arranges what the state already provides. (Exception: `lib/api.ts` may gain no new endpoints — `GET /library` already exists and is the sidebar's data source.)
- Existing aria-labels are kept wherever the element survives; tests update where the DOM legitimately changed, never to paper over a regression.

## Deliverables (by UX.md section)

1. **Skin (§1):** `globals.css` token revaluation (accent → white ramp, `--info` decoupled — exact values in UX.md §1.1); Fontsource Newsreader (400/500) imported so the serif is real; focus-ring check. Sweep: no `text-brand`/`bg-brand-soft`/`border-brand-line` usages left carrying chrome meaning (they now resolve to monochrome values, but each remaining usage must be intentional per UX.md §1.1); the never-defined `text-brand-fg` utility usages die with the redesigned components.
2. **App frame (§2):** `components/AppShell.tsx` + `components/Sidebar.tsx` (wordmark→home, New study, Recents, Topics, hover-trash + relocated undo-toast logic, collapse: docked on Home/Topic, overlay on Study, `nebula.sidebar.collapsed` persistence, Esc/click-outside for overlay).
3. **Composer (§3):** `components/Composer.tsx` shared by Home and ChatPanel — chip row (attachment / source status / pinned reference), auto-growing textarea, Enter/Shift+Enter, ghost attach icon, filled send icon button, error line. Both old input clusters deleted.
4. **Home (§4):** greeting + composer only, centered; copy "What would you like to learn?"; library section removed (sidebar owns it).
5. **Topic dashboard (§5):** header + actions (one primary: "Continue: …"), progress strip, plan card with monochrome status icons + row navigation, studies card, empty-plan invitation, skeleton loading.
6. **Plan flyout (§6):** restyled TopicStrip aside, opened from the study top bar; monochrome; status icons shared with §5.
7. **Study (§7):** top bar (sidebar toggle, breadcrumb, conditional coverage caption — "0/0 covered" must be impossible); **canvas left / chat right**; always-split (delete `chat_only` phase, morph machinery, `data-phase`); hairline divider with 8px hit area (keep clamp + storage key); chat rail without internal header; monochrome action chips; composer integration; canvas empty state (run-active "preparing" variant vs "send a message" variant, parsing-source chip).
8. **Cleanup:** remove `framer-motion`/`motion` from `package.json` if the morph deletion leaves it unused (verify with a grep first); delete orphaned components/styles this phase's changes create; CLAUDE.md updated in the same commit (design authority pointer to `docs/design/UX.md`, conventions line about token values no longer "carried from v1 verbatim", component map additions).

## Pre-named tests (define done)

Update: `HomePage` tests (composer semantics, library section gone), `StudyShell.test` (always-split, canvas-left order, no `data-phase`), `App.test` routing smoke.
New: `Sidebar.test` (sections render from library data; delete → undo restores; wordmark navigates), `Composer.test` (Enter submits / Shift+Enter newline; disabled when empty; chip render + remove; attach wiring), `TopicPage.test` (plan rows route per started/unstarted; primary continue button only with next item; empty-plan invitation; progress caption math), study top bar test (coverage caption hidden when no plan items; breadcrumb links; flyout opens).
All existing suites (stream reducer, blocks, seam fixtures) stay green untouched — they are the proof the UI layer didn't leak downward.

## Out of scope

- Mobile/responsive fine-tuning beyond "don't regress" (UX.md §8). New features, new endpoints, canvas block renderer redesigns (tokens re-value under them; their layout is phase-6 work and stays). Any spec-level behavior change.

## Definition of done

- [ ] `make verify` green (lint, typechecks, backend 207 + frontend suites with the updates above); CI green.
- [ ] Browser QA against UX.md's per-screen checklists (§4, §5, §7 QA lists), run with seeded data + `FAKE_MODEL=1`, including: fresh lesson launch (preparing state → blocks stream left), free study (send-a-message state), rail resize persistence, sidebar delete/undo, overlay sidebar on study, Esc behaviors, mid-composition reload recovery still intact.
- [ ] A visual pass at 1280×800 and a narrow (~1024) width: no horizontal scroll, no clipped controls, dark-theme contrast holds.
- [ ] Grep-level sweeps: no "Begin"/"Attach source"/"Send"/"Delete"/"Close" text buttons in chrome; no `data-phase`; no `0/0`; no boxed lone icons.
- [ ] CLAUDE.md truthful in the same commits; `.env.example` untouched (nothing here is config).

## Suggested commit split

1. `feat: monochrome skin tokens + bundled Newsreader + lucide icons`
2. `feat: app shell with collapsible sidebar; home reduced to greeting + composer`
3. `feat: topic dashboard layout`
4. `feat: study screen redesign (canvas left, always split, top bar, unified composer)`
5. `chore: drop framer-motion, CLAUDE.md/design-doc pointers` (fold into 4 if trivial)
