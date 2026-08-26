# Nebula v2 — UX & visual design (normative)

**Status: normative.** This document is the design authority for every user-facing screen, the same role `docs/PROMPTING.md` plays for prompt surfaces. Implementation work orders point here; browser QA verifies against the checklists here. On conflict with existing code, this document wins. On conflict with `NEBULA_V2_SPEC.md` (interaction semantics, protocol, data), the spec wins — this document styles the spec's behavior, it never changes it.

Defined 2026-07-19 by Estéfano + driver, screen by screen. Decisions are logged at the bottom.

## 0. Design references and stance

Two references, used for different things:

- **Linear** — restraint. Monochrome chrome, hairline borders, dense quiet lists, icons over text buttons, one accent-weight action per view, nothing decorative. When in doubt, pick the quieter option.
- **Claude (claude.ai)** — the composer pattern (one surface, actions docked inside) and the "serif is the voice" idea: serif for editorial moments, sans for all chrome.

The test for every element: *would Linear ship this?* If it has a border it doesn't need, a color that isn't carrying meaning, or a text label where an icon is conventional, the answer is no.

## 1. Design language

### 1.1 Color: monochrome chrome, color only in content

The single biggest change from the current build: **the periwinkle-blue brand accent is removed from all chrome.** Buttons, links, focus rings, selection states, chips, and highlights are monochrome (white/grey ramp). Color appears in exactly two places:

1. **Canvas content** — the study accent ramps (mint, apricot, periwinkle, lilac, rose, gold, cyan) on canvas blocks, unchanged.
2. **Semantic states** — `correct` (green) and `warning` (amber) for quiz results, errors, and failed states; `info` (soft blue) for content-level info callouts only, never chrome.

**A semantic state belongs to the system, never to the lesson.** Amber means the software did something the learner did not ask for: a block that could not be produced, an illustration that degraded, a run that died, an answer that was wrong. A block that *teaches* a trap is content, so it takes a study accent ramp (rose) and leaves amber alone. The two must never share a card: on a canvas where blocks arrive mid-run, one treatment cannot mean both "here is a trap in the material" and "this broke".

Token changes in `globals.css` (values only — token *names* are frozen, this is the "v5 Monochrome" revision of the skin):

| Token | New value | Note |
| --- | --- | --- |
| `--nebula-accent` | `#f6f7f9` (= `--fg`) | chrome accent is now white |
| `--nebula-accent-strong` | `#ffffff` | |
| `--nebula-accent-soft` | `rgba(246, 247, 249, 0.08)` | quiet tint for chips/hover |
| `--nebula-accent-glow` | `rgba(246, 247, 249, 0.22)` | hairline emphasis |
| `--info` | `#7aa5e0` (literal, decoupled from accent) | content-level info only |
| `--info-soft` | `rgba(122, 165, 224, 0.14)` (literal) | |

Everything else (surfaces, fg ramp, edges, correct/warning, study accents) is unchanged. `--color-ring` follows `--nebula-accent` and becomes a white focus ring — correct.

Rule of thumb after this change: if an element is interactive chrome, its resting color is `fg-muted` or `fg-secondary`, its hover/active color is `fg`, and its emphasis mechanism is surface (`surface-2`) or the filled-white primary treatment — never hue.

### 1.2 Typography

- **Sans (`--font-ui`)** — all chrome: sidebar, buttons, chat messages, labels, lists, captions.
- **Serif (`--font-editorial`)** — editorial moments only: the home greeting, the topic page title, canvas block headings (existing), and the study canvas empty-state title. Never in the sidebar, buttons, or chat.
- **Newsreader must actually be bundled.** It is currently only a font-stack name falling through to Georgia. Add self-hosted Fontsource packages (`@fontsource/newsreader`, weights 400 and 500) imported in `globals.css`. No external font requests.
- Scale: page titles serif 30–36px; section labels 11px uppercase tracked `fg-faint`; body/UI 14px; captions/metadata 12–13px `fg-muted`. Two weights only: 400 and 500.
- **Measure: 45–75 characters for prose.** The canvas prose column is capped at `max-w-lg` (32rem, see §7.4); chat prose is already inside the band at the rail's widths. Because `text-sm` is the app's most-used size, it is the size the column is chosen for: whatever cap a surface takes, the *smallest* prose on it is what has to clear 75ch.
- **`--fg-faint` carries 11px labels and 12px captions, which WCAG 1.4.3 treats as normal text.** Its value is therefore bounded by 4.5:1 against every surface step, `--surface-3` being the binding one. `styles/tokens.test.ts` fails if a revaluation drops below it.

### 1.3 Controls

- **Primary button** — filled `bg-fg text-bg-deep`, radius 8px, height 32px (36px for hero contexts), weight 500. **At most one per view.** Disabled: `bg-surface-3 text-fg-faint`.
- **Secondary button** — hairline `border-edge`, `text-fg-secondary`, transparent bg; hover `bg-surface text-fg`.
- **Ghost / icon button** — no border, no bg, `text-fg-muted`; hover `bg-surface-2 text-fg`. Icon buttons are 28×28px hit targets with 16px icons. **No boxes around lone icons** (the boxed `+` is exactly what we're removing).
- **Destructive** — ghost; hover `text-warning`. Never a filled red button in this product.
- **Icons** — `lucide-react` (new dependency; justification: replaces ad-hoc text glyphs `+`/`×`/"Delete"/"Close" with a consistent 16px outline set). Default 16px, `fg-muted` resting, `fg` on hover. Icon-only buttons keep their current `aria-label`s.
- **Text buttons like "Delete", "Close", "×" are banned in chrome** — use icons with aria-labels (trash, x, plus, panel-left, chevron-right, arrow-up, paperclip/plus).
- **Focus** — `focus-visible` only: 1px ring in `--color-ring` (the white accent ring; no blue). **Never `edge-strong`**: measured on `surface`/`bg-elev` it comes out around 1.5–2.3:1, below both WCAG 1.4.11's 3:1 and the ~7:1 browser default it displaces. An element that leaves the default outline alone is fine; an element that sets `outline-none` owes a replacement in the same rule.

### 1.4 Surfaces, borders, radius, motion

- Elevation by surface steps (`bg` → `bg-elev` → `surface` → `surface-2`), not shadows. Shadows only on true overlays (flyout, overlay sidebar, toasts).
- Borders: `edge-faint` for structure (card outlines, dividers), `edge` for interactive boundaries (composer), `edge-strong` for focus/drag states only.
- Radius: 8px controls, 12px cards, 14px composer.
- Motion: hover/color transitions 150ms ease-out; entrance = opacity + 2px rise, ≤250ms; **no layout morph animations** (the chat→split morph is removed, §7). Resting layout must never depend on an animation frame (established rule).

### 1.5 UI copy

- Sentence case everywhere. No terminal punctuation on labels/buttons. Verb-first buttons ("New study", "Start lesson"). No "please", no exclamation marks, no em-dashes in UI copy.
- Empty states are invitations, one line, optionally + one action. Never "Nothing here yet."
- Errors: what happened, then what to do, one sentence ("Your message could not be sent. Try again.").

## 2. App frame (new)

Every screen renders inside an `AppShell`: a left **sidebar** plus the page content. This replaces the current shell-less pages and absorbs the library UI from Home.

### 2.1 Sidebar anatomy (top to bottom)

Width 240px, `bg-bg-elev`, right hairline `edge-faint`, internal padding 12px, sans throughout.

1. **Header row** — wordmark `Nebula` (serif, 16px, `fg`), clickable → `/` (this *is* the Home button; no other Home affordance exists anywhere). Right: collapse icon button (panel-left icon, ghost).
2. **New study** — one row: plus icon + "New study", `text-fg`, weight 500, hover `bg-surface-2`. Navigates to `/` and focuses the composer. The only elevated-treatment item in the rail; still monochrome.
3. **Recents** — section label, then up to 12 studies from `GET /library` ordered by `last_activity_at` desc. Row: 13px, `text-fg-muted`, single line truncated, radius 7px. Hover: `bg-surface-2 text-fg` + trash icon fades in at right. Active route: `bg-surface-2 text-fg` persistent. Click → `/studies/{id}`.
4. **Topics** — same row pattern → `/topics/{id}`. Hover-trash likewise.

Empty states: Recents empty → one caption line "Your studies will appear here" under the label. Topics empty → section hidden entirely.

**Delete** = hover trash icon → **confirmation dialog** → delete + the bottom-right **undo toast** (8s, restyled per §1). The delete/undo/restore logic lives at the shell level since the sidebar is app-wide.

The dialog is the small one the case needs, not a component library: `role="dialog"`, `aria-modal`, `max-w-sm` on `bg-bg-elev` over a `bg-bg-deep/70` scrim, title "Delete this {study|topic}?", one line naming the item and the fact that undo is brief, then **Cancel** (secondary, autofocused) and **Delete** (ghost, hover `text-warning` per §1.3 — never a filled red button). Esc and click-outside cancel. **The trash icon alone is not the gesture**: it sits ~8px from the row that opens the study, and the toast behind it is a timer, not a recovery mechanism — no trash route exists (spec §460 puts one out of MVP scope), `/library` filters deleted rows out, and `GET /studies/{id}` 404s afterwards, so once the toast lapses the only path back is the restore endpoint by hand.

### 2.2 Sidebar behavior by route

- **Home, Topic** — docked: sidebar occupies layout width, content flows beside it. Collapsing hides it completely; a ghost panel-left toggle stays fixed top-left of the viewport. Collapsed state persists (`localStorage: nebula.sidebar.collapsed`).
- **Study** — never docked (the canvas needs the width). The study top bar's toggle opens the sidebar as an **overlay**: fixed left, full height, `shadow-lg`, above a `bg-bg-deep/70` scrim, above content. Click-outside or Esc closes it. Same component, same contents. It is a **modal drawer** and carries the full contract in §8.

## 3. Shared component: Composer

One component (`components/Composer.tsx`), used on Home and in the study chat rail. Replaces both current input clusters (Home's input+`+`+Begin row; ChatPanel's textarea+"Attach source"+"Send").

Anatomy, one bordered surface (`bg-surface`, `border-edge`, radius 14px, padding 12px):

1. **Chip row** (only when chips exist) — small pills (`bg-surface-2`, radius full, 12px text):
   - Pending attachment (Home): file icon + filename + x icon to remove.
   - Source status (Study): "Preparing {file}…" (`fg-muted`) / "{file} · {n} pages ready" (`fg`) / "{file} could not be read" (`text-warning`). Monochrome — no blue ready-state.
   - Pinned block reference (Study): "Referencing: {label}" + x icon. Quiet tint `bg-surface-2`, not accent-soft.
2. **Textarea** — transparent, borderless, auto-growing 1→8 lines, placeholder `fg-muted`. Enter submits; Shift+Enter inserts newline. Autofocus per current rules (Home always; Study when no messages).
3. **Action row** — left: attach = ghost plus icon button, **no box**; opens the same file input (.pdf/.pptx). Right: send = 28px filled button (`bg-fg`, arrow-up icon in `bg-deep`), disabled (`bg-surface-3 text-fg-faint`) until content is non-empty or (Home) a file is attached. Busy: disabled + subtle pulse; no text swap.

Errors render as one `text-warning` line below the composer (`role="alert"`).

Placeholders: Home "Ask a question or name a topic". Study "Ask a question or continue the lesson".

## 4. Screen: Home

Purpose: start a study. Nothing else.

- AppShell with docked sidebar. Main area contains **only** the greeting and the composer, horizontally centered, vertically centered at ~45% viewport height.
- Greeting: serif, 32–36px, `fg`, centered: **"What would you like to learn?"**
- Composer below (max-width 576px, full-width within), 20–24px gap.
- The library section is deleted from this page (it lives in the sidebar). The undo toast remains (shell-level).
- Create-study error: one warning line under the composer.
- No suggestion chips, no secondary content. If the page feels empty, that is the design.

QA checklist: greeting copy exact; Enter submits, Shift+Enter newline; attach → chip appears in composer with working remove; send disabled when empty and no file; success navigates to the study with bootstrap state; sidebar shows the new study in Recents on return.

## 5. Screen: Topic (dashboard)

Purpose: everything about one topic at a glance — Linear project-overview pattern. Replaces the current single-column page. No "Home" button (sidebar wordmark covers it).

Layout: AppShell docked; content `max-w-5xl` centered, `px-8 py-10`.

1. **Header** — left: "Topic" kicker removed (redundant); topic name serif 30–34px; goal line below, `fg-secondary`, max 2 lines. Right (top-aligned): secondary button "New study"; **primary** button "Continue: {next item title}" only when an accepted plan has a next item (this is the view's one primary; truncate the title to keep the button ≤ ~28ch).
2. **Progress strip** — only when an accepted plan exists: 2px bar full-width (`bg-surface-3` track, `bg-fg` fill = covered/total) with right-aligned caption "{covered} of {total} covered" (13px `fg-muted`).
3. **Content grid** — `grid-cols-[5fr_3fr]` gap 16px, stacking to one column under `lg`:
   - **Learning plan card** (left) — card = `bg-surface`, `border-edge-faint`, radius 12px. Card header: label "Learning plan" (11px uppercase `fg-faint`), plan title (14px `fg`, 500), overview (13px `fg-muted`, 2-line clamp). Below, plan item rows separated by `edge-faint` hairlines; each row: **status icon** + title (14px `fg`) + objective (13px `fg-muted`, 1-line truncate) + chevron-right on hover. Whole row clickable: has study → open it; else → start lesson. The next item carries a small "Next" tag (11px, `bg-surface-2 text-fg-muted`, radius full). Busy row: `fg-muted` "Starting…" caption; row-level errors as one warning line under the card.
   - **Studies card** (right) — header: label "Studies" + count. Rows: title (14px `fg`) + "Last active {date}" (12px `fg-muted`), hairline-separated, hover `bg-surface-2` + chevron. Empty: "No studies yet."
4. **Status icons** (monochrome, 14px, used here and in the plan flyout): not started = outline circle (`edge-strong`); in progress = half-filled circle (`fg`); covered = filled circle with check (`fg-muted` fill, `bg-deep` check).
5. **No plan yet** — the plan card renders an invitation instead of rows: "No plan yet" (14px `fg`, 500) + "Start a study to shape this topic's learning path." + secondary button "Start a study" (existing create-topic-study mutation).

Loading: 3 skeleton rows per card (`bg-surface-2` pulse). Error: quiet inline warning line, page never blanks.

QA checklist: primary button appears only with a next item and launches/opens correctly; progress bar math matches coverage; plan rows route correctly for both started and unstarted items; empty-plan invitation works; delete of this topic from the sidebar while on the page navigates home.

## 6. Plan flyout (study screen companion)

The existing right-side flyout (`TopicStrip` aside) is kept, restyled: opened from the study top bar (§7). Width `max-w-md`, `bg-bg-elev`, left hairline, `shadow-lg`, over a `bg-bg-deep/70` scrim. It is modal and carries the overlay contract in §8. Header: topic name (serif 20px) + x icon button. First row: "Open topic dashboard" as a quiet link row (`fg-secondary` + arrow-up-right icon, hover `fg`). Plan items: same status icons + title rows as §5, current item marked with the "Next" tag treatment (`bg-surface-2`), **not** an accent tint. "Open study" links become chevron rows. Esc and click-outside close it.

## 7. Screen: Study

Purpose: the product. Canvas is the star; chat is the companion rail.

### 7.1 Structure

```
┌──────────────────────────────────────────────┐
│ top bar (h-12)                               │
├─────────────┬─┬──────────────────────────────┤
│             │ │                              │
│ CHAT RAIL   │d│  CANVAS (flex-1, right)      │
│ (left,      │i│  blocks column, max-w-3xl    │
│ 25–50%,     │v│  centered, scrolls           │
│ persisted)  │ │                              │
│ composer ⌄  │ │                              │
└─────────────┴─┴──────────────────────────────┘
```

- **Chat left, canvas right.** The rail width preference keeps its storage key and 25–50% clamp, now applied to the left rail and measured from the left edge. The rail also carries a **340px floor**, capped at 50% so a narrow window can never starve the canvas: below 340px the composer's attach and send buttons and any pinned-block chip have no room and clip, because `<main>` clips rather than scrolls.
- **The two-phase `chat_only` → `split` morph is removed.** The study screen always renders the split layout; before any blocks exist the canvas shows its empty state (§7.4). `StudyPhase`/`data-phase` and the entrance-width animation machinery go away.
- **Divider** — 1px visual line (`edge-faint`), 8px invisible hit area, `cursor-col-resize`; hover/drag: line becomes `edge-strong`. (Currently a 16px bar — too heavy.)

### 7.2 Top bar

Height 48px, `bg-bg`, bottom hairline `edge-faint`, px-16px. Replaces both the TopicStrip banner and the in-rail "TUTOR / {title}" header.

- Left: sidebar toggle (ghost panel-left icon) + breadcrumb: topic name (`fg-muted`, hover `fg`, → topic page) + `/` separator (`fg-ghost`) + study title (`fg`, 14px, 500, truncate). Standalone study: title only.
- Right: coverage caption "{covered}/{total} covered" (13px `fg-muted`) — **rendered only when the topic has an accepted plan with items** (`plan_item_count > 0`; "0/0 covered" must never appear). Clicking it opens the plan flyout. When there is no plan but there is a topic, a ghost list icon opens the flyout instead.
- Right, left of the coverage control: the **provenance mark** — the canvas-level, resting answer to where the lesson came from (spec §254). It counts **the sources the canvas actually cites**, never the sources attached to the study — a deck can be uploaded, parsed and never drawn on, and a resting mark reading "Grounded in 1 source" above blocks the lens then labels "From the tutor’s own knowledge" is an always-on claim the on-demand detail contradicts, which is the one failure this surface exists to prevent. With at least one cited source it is the lens toggle (§7.4), labelled "Grounded in {n} source(s)" on the same 13px caption, `fg-muted` at rest, `bg-surface-2 text-fg` when pressed, monochrome, carrying `aria-pressed`. With none it is a plain caption, "From the tutor’s own knowledge", and **no toggle**: with nothing grounded a lens would answer identically for every block, which is the same as marking none. It renders on every study, which is also what stops the standalone study's right side being empty.

### 7.3 Chat rail

`bg-bg-elev`, no internal header. Top-to-bottom: messages scroll region → composer.

- **User messages** — right-aligned bubble, `bg-surface-2`, radius 12px, **`w-fit`** and max-width 85%. `max-w` caps a bubble but cannot shrink one: without `w-fit` a block-level article draws the same slab around "hello" as around a paragraph.
- **Tutor messages** — no bubble, plain `fg-secondary` text, rendered as GitHub-flavoured Markdown (`ChatMarkdown`), max-width 92%. One voice needs no avatar and no label.
- **Run header** — **one** persistent 13px `fg-muted` element per run, above that turn's text, carrying every phase (`awaiting` → `thinking` → `tool` → `responding`). It never becomes a different widget mid-run: a 3×3 wavefront loader, a label naming the run's current step in contextual active copy, and an elapsed clock in `tabular-nums`. Reasoning content is never rendered; only that reasoning is happening.
  - **Settled** — the label freezes in completed copy and gains `· {N} steps · {duration}` when there was more than one step, then auto-collapses unless the learner toggled it. The count never appears alone: a header that says only "3 steps" names nothing.
  - **Failed** — the header states the failure, the trace **stays expanded and never auto-collapses**, completed steps keep their checks, and the step it died on is marked as the failure point. It carries `role="alert"`, so the announcement and the evidence are the same element rather than a disconnected panel. This is the one state where hiding detail is exactly wrong (phase 15: a failed run looked identical to a hung one).
  - **Duration is a client measurement** of the wait the learner sat through, so a run restored from history shows no duration rather than a number derived from clock skew.
  - **No animation may gate visibility.** Both animations brighten from an already-visible resting state, so a run whose animations never run (hidden tab, reduced motion) still reads correctly. Under `prefers-reduced-motion` the loader freezes dim, the label freezes legible, and the clock keeps ticking — it is a timer, not an animation.
  - `warning` is permitted here, on the failure mark and message only. It is a semantic state, not chrome, and matches the existing degraded-block and error treatments.
- **Empty rail** — when the scroll region would render nothing at all (no messages, no live turn, no failed run, no chips), one caption line at the top: "Your conversation with the tutor appears here." It is the rail's own description, not a second copy of the canvas's invitation, because a lesson launched from a topic fills the canvas without anyone having spoken.
- **Action chips** — monochrome: `border-edge bg-surface text-fg`, hover `bg-surface-2`. No accent tint.
- **Composer** — shared component (§3). The separate source-chip strip above the form is removed; source and pinned-reference chips live in the composer chip row.

### 7.4 Canvas

- The canvas pane is `bg-bg`, padded `py-8 pl-10 pr-6` (the left padding is the block gutter, below). Block entrance stays CSS-driven (fade + rise ≤250ms). Inside it the blocks lay out on **two tracks**:
  - **Prose track** — `max-w-lg` (32rem) centered. This is the measure: at the default 35% rail on a 1440px window it puts a lead paragraph at 60 characters, a key point at 61 and 14px card text at 71, against 106 / 66 / 87 uncapped.
  - **Full-bleed track** — the pane's width, unchanged. `chart`, `code`, `comparison`, `flow`, `formula`, `misconception`, `table`, `timeline`. A measure is a rule about returning the eye along a line of prose, and none of these are read that way: they lay out horizontally, in columns, a plotted area, a drawn graph, display math, or code lines, and narrowing them costs legibility instead of buying it. `planFlow` makes that concrete by degrading a diagram to a text summary once the pane cannot hold it above `LEGIBLE_SCALE`.
  - The rule the split has to keep: **nothing on the canvas is ever wider than it was before the cap.** Every block is either capped or left alone.
- **Per-block actions live in the canvas's left gutter, and the block itself is never a click target.** The gutter is the blocks column's own left padding (at least 36px, since the pane clips horizontal overflow). Each block hangs a vertical control set there, aligned to its top edge: 28×28px ghost icon buttons with 16px icons, `opacity-0` at rest, revealed by `group-hover` and by `focus-visible`, never by an animation. Hovering a block draws a 1px `edge` outline at `outline-offset-4` — the block still reads as one unit, without a cursor change that cannot say what a click would do. The set holds one control today: **"Ask about this"**, which attaches the block to the learner's next message. It costs one focus stop per block, and it is the only keyboard path to referencing a block. It carries a native `title` tooltip as well as its `aria-label` — the repo's only one, deliberately: this is a **product-specific** action whose icon cannot be guessed the way a close or a sidebar toggle can, and the complaint that raised the control was precisely that the affordance never said what it did. Standard icons do not get tooltips.
- **Quiz blocks** are the one place semantic color is load-bearing, and the one place a click must not commit.
  - **Select, then confirm.** Choice options (`multiple_choice`, `true_false`) are a radio group — one tab stop, arrow keys move within it — rendered as full-width rows on `surface`, the selected row `surface-2` with a filled dot. Below them, one **Check** button (secondary per §1.3, so the composer's send stays the view's only primary), disabled until something is selected. `fill_blank` keeps its text input and the same Check button; `open` still routes the learner to the chat. **One click may not submit**: the server records one interaction per block revision permanently, offers no second attempt, and cancels any in-flight run on a wrong answer, so a slip also kills the lesson streaming onto the canvas. The confirm step earns its tap here in a way it would not in a drill.
  - **The answered state shows the answer, not just a verdict.** Retrieval practice without corrective feedback is the one thing the learning literature is unambiguous about, so the options stay on screen: the right one marked "Correct answer", the learner's miss marked "Your answer". Quizzes with no options list the same two rows from `correct_answer` and the recorded answer. Explanation last.
  - **Right and wrong differ by more than a word.** Correct = `border-correct/40` on `bg-correct-soft`, header in `correct` with a check icon, plus the one-shot `correct-pulse` under `motion-safe:` only. Wrong = the same shape in `warning` / `warning-soft`, matching the existing degraded-block and failed-run treatments. This is §1.1's sanctioned semantic-state exception, not chrome. **No animation gates visibility**: the box rests at full opacity and the pulse only adds an outward box-shadow, so a tab that never runs a frame still reads correctly.
- **Empty state** (no blocks yet), centered vertically: one caption (14px `fg-muted`), and **no title** — the top bar already names the study, and until the first composition names it that title is still `Untitled study`, which is not worth 24px of serif in the middle of a 24.7s wait:
  - Run active (e.g. a lesson launched from the topic page): "Your tutor is preparing the lesson…" with the same quiet pulse.
  - No run, nothing said yet: "Send a message to begin. The canvas fills as the lesson unfolds."
  - No run, but the learner has already spoken: "The canvas fills as the lesson unfolds." An invitation stops being one the moment it has been taken; keyed off `blocks.length` alone this told a learner to do the thing they had just done.
  - If a source is still parsing, append its status chip beneath the caption.
  This is what fixes the "thrown into an empty screen" feeling: the user sees the stage and knows what will happen. Lessons launched from a topic already auto-start their first run (backend behavior, unchanged) — the empty state's active-run variant covers the TTFT window.
- **Provenance lens**, off by default, toggled from the top bar (§7.2). When on, every rendered block carries one 12px `fg-muted` line directly above its content, inside the block wrapper beside the degraded notice. **Total coverage is the load-bearing property**: silence about the blocks the tutor wrote is exactly what makes the mark on the grounded ones unreadable, so there are three wordings and no blanks. "From {filename}, page {n}" when the block carries `source_refs` — `SourceRef` is `{source_id, page_number}`, page granularity with no span, so nothing finer than a page may be designed. "Made by the tutor to explain" for `analogy`, `misconception`, `worked_example` and `illustration`, which the compose brief tells the Composer to invent: their being unsourced is the block working as intended, not a gap. "From the tutor’s own knowledge" for every other unsourced block. The line is static text and never a control, so it adds no focus stop per block and no animation gates it. Pending and failed blocks carry none; they assert nothing yet. **Never a confidence signal** — provenance is a fact about where a claim came from, and confidence cues measurably amplify overreliance (§9).
- Toasts (memory undo bottom-right, compaction notice top-center) keep their placements; links inside them are `fg` underlined on hover, not accent-colored.

QA checklist: fresh lesson from topic → split layout immediately, "preparing" state, first blocks stream into the right canvas; free study → "send a message" state; rail resize persists across reload; breadcrumb routes; coverage caption absent on plan-less studies; flyout opens from coverage; mid-composition reload still recovers (existing seam behavior, untouched); the gutter action appears on hover and on keyboard focus and the pinned-block chip appears in the composer and clears; selecting text in a block and answering a quiz leave the composer untouched; a quiz option selects without submitting and Check commits it; a miss names the answer that was wanted; the rail says what it is for when it is empty and stops once a message exists; the canvas drops "send a message to begin" once the learner has; the composer rings when its textarea takes focus; the provenance mark reads on a standalone study, a sourceless study offers no lens, and the lens on a sourced study marks every block including the ones the tutor wrote.

## 8. States and feedback (all screens)

- **Loading** — skeleton rows/shapes (`bg-surface-2`, pulse), never bare "Loading…" text on Home/Topic/sidebar. Study initial load may keep a minimal quiet text state (it is sub-second locally).
- **Errors** — inline, quiet, one warning line near the failed thing. The page never blanks; retry is a normal control.
- **Empty** — one invitation line (+ one action where natural). Defined per surface above.
- **Keyboard** — Enter/Shift+Enter in composers; Esc closes flyout and overlay sidebar; focus-visible rings per §1.3. Existing aria-labels are kept wherever the element survives.
- **Overlays** — anything that covers the page (overlay sidebar, plan flyout, delete confirmation) carries the same four things, via `lib/useModalFocus`: a `bg-bg-deep/70` scrim, `role="dialog"` + `aria-modal="true"` + a name, focus moved to its first control on open and trapped inside while it is open, and focus returned to the control that opened it on close. Esc closes the topmost one. An overlay that covers the page but leaves the tab order alone is worse than no overlay: it makes the learner walk the controls it is hiding.
- **Model-authored text renders through `PhraseMarkdown`** (or `InlineMarkdown` where the field is a prose column). The compose brief tells the Composer that inline emphasis is fine in every block's text, so a renderer that prints the raw string shows the learner the asterisks. It is applied per field, not per block, because only the renderer knows which of its fields are prose: code payloads, LaTeX, filenames, URLs, symbols, language names and diagram node labels stay raw.
- **Small screens** — out of scope for this pass. Do not regress current behavior; the sidebar simply defaults to collapsed/overlay under `lg`.

## 9. Decision log

- 2026-08-27 — **The canvas has a measure, and figures are exempt from it.** Measured at 1440x900 with the rail at its 35% default (923px of pane), `Canvas.tsx` carried no `max-w` at any breakpoint: a lead paragraph ran 106 characters, a key point 66, and 14px card text 87 — against a 45–75 band, with the page's own `h1` set in Newsreader at 36px and -0.025em declaring editorial intent the body then contradicted. Dragging the rail to its 50% maximum was the only way to a readable line, which costs the lesson half the screen, so the rail was never the fix. **Prose is capped at `max-w-lg`, chosen so the smallest prose size (`text-sm`, the app's most common) clears 75ch; blocks that lay out horizontally keep the pane** (§7.4). This supersedes the §7.4 line "blocks column `max-w-3xl` centered, `px-8 py-10`" from 2026-07-19, which was never implemented and which measured 82ch for body prose anyway — a value ratified before the canvas moved into a resizable pane. Rejected: **one measure for everything**, because `planFlow` already degrades a diagram to a text summary below `LEGIBLE_SCALE` and 32rem would push graphs that render today over that edge; **raising `text-sm` prose to 16px across the canvas**, which is a type-scale change with 68 call sites and would only move the same problem to a wider column.
- 2026-08-27 — **A misconception is content; a broken block is chrome.** `MisconceptionBlock` and the "This block could not be produced" alert wore the identical `border-warning bg-warning-soft`, and `--nebula-rose` is aliased to `--warning`, so warning, error and misconception were one colour on a canvas where blocks arrive mid-run. The misconception moves to the **rose study accent** — a content ramp, which §1.1 has always allowed on canvas blocks and which nothing used until now — and the failure notice becomes chrome: `border-edge bg-surface`, an amber `TriangleAlert` mark, and the same treatment for the degraded notice and the failed illustration, which had a third copy of the amber card. Amber stays the semantic failure state everywhere else (failed run header, wrong quiz answer, degraded block), so nothing ratified is reversed. The mark is an icon as well as a hue, so the distinction survives colour vision deficiency. `AnalogyBlock`'s "Where it breaks" label moves to rose for the same reason: it is the lesson pointing at a limit, not the software failing.
- 2026-08-27 — **`--fg-faint` was raised 0.40 → 0.50, and overlays became modal.** The token measured 3.46–3.65:1 across the surface ramp while carrying 11px section labels and 12px captions (`Sidebar`, `TopicPage`), a WCAG 1.4.3 failure; 0.50 is the first step that clears 4.5:1 on every surface, and it now measures 4.57–5.05:1. Separately, both page-covering overlays were non-modal: the sidebar drawer had no scrim at all (drawer `bg-bg-elev` over a chat rail that is also `bg-bg-elev`, separated by `shadow-lg` on near-black plus one hairline, so the conversation stayed fully bright behind it, sliced mid-word) and neither it nor the plan flyout had a dialog role, a focus move, a trap, or a restore. Measured on a 25-block study: 60 focusable elements on the page and the drawer's own first item at document-order stop 36. Both now follow §8's overlay contract, and so does the delete confirmation, which had the role and an autofocus but no trap and no restore.
- 2026-08-26 — **Every irreversible action gets a confirm step, a durable undo, or a recovery route. A timer is none of the three.** Deleting a study was one click on a hover-revealed trash icon ~8px from the row that opens it, with recovery living entirely in an 8s toast that had no hover pause, no reset and no keyboard path. After it lapsed there was nothing: no trash route, `/library` filters `deleted_at IS NULL`, `GET /studies/{id}` 404s, and a reviewer recovered a study only by curling `POST /studies/{id}/restore` — an endpoint the UI never called. Gmail's 10s undo is safe *because* Trash exists behind it; this shipped the fast half without the recovery half. **Confirmation dialog**, reversing the 2026-07-19 "no confirmation dialogs" line in §2.1. Rejected, with reasons: **a trash/recovery route** — the honest fix, but spec §460 rules a trash UI out of MVP and no endpoint lists soft-deleted rows, so a frontend-only version would be a per-browser localStorage ledger that is lost on a cache clear and blind to anything deleted elsewhere, i.e. a recovery route that does not recover; **a longer timer or a hover-pausing toast** — still a timer, and the brief's rule names timers as the thing that is not a fix; **making the trash icon a two-step press-and-hold** — undiscoverable and no better protection than a dialog. The undo toast stays behind the dialog as the cheap second chance.
- 2026-08-26 — **A study URL that 404s now says a way out.** The error state rendered `"Study unavailable."` as text on a bare page, and the study route is the one route that never docks the sidebar, so it was the only screen in the app with no navigation at all. Now a centred `warning` line plus a secondary "Back to home". (Noted, not fixed: react-query retries the 404 three times, so the way out only appears after ~7s of "Loading study…" — a separate change with its own blast radius.)
- 2026-08-26 — **A quiz click selects; a second deliberate act submits.** Each option was a bare `<button>` whose `onClick` posted the interaction, which the server records per block revision **permanently**, with no second attempt, and which additionally cancels any in-flight run when the answer is wrong — so a misclick both spent the question and killed the lesson mid-stream. Duolingo and Khan both require an explicit *Check*; one-click buys rhythm, which is real value in a drill and worth nothing in a tool that records the result forever. Options became a radio group (also the first keyboard path through them) with a disabled-until-selected Check. Backend contract untouched.
- 2026-08-26 — **A wrong answer shows the right one, in a box that looks wrong.** The answered state replaced the options entirely with "Not quite" + explanation: neither the learner's choice nor the correct answer was rendered anywhere, though `payload.correct_answer` was already client-side. That is a teaching defect, not a UI nit — corrective feedback is the least contested finding in the retrieval-practice literature. The options now stay, marked. Separately, `{correct ? "Correct" : "Not quite"}` rendered in the same `bg-bg-elev` box at the same size and colour either way, while `--correct`, `--correct-soft` and `@keyframes correct-pulse` had sat unreferenced since v3. Either use the tokens that were built for this or delete them; they are used. Rejected: a confidence or score cue of any kind (see the provenance entry — the 2026 overreliance finding applies here too).
- 2026-08-26 — **The product's primary control got a focus indicator, and two rings that measured worse than the default were replaced.** The composer textarea set `outline-none` with no replacement and the form had no `focus-within`/`:has()` treatment: measured focused, `outlineStyle: "none"`, `boxShadow: "none"`, border unchanged — a WCAG 2.4.7 failure on the one control the whole product is built around. The surface now carries a 1px `--color-ring` ring scoped to `:has(textarea:focus-visible)` (~18:1 on `bg-elev`). The app had exactly three custom focus rings; the other two used `edge-strong` and measured ~2.3:1 (quiz input) and ~1.5:1 (run-trace toggle), i.e. **worse than the browser default they displaced**, while every element that left the default alone measured ~7:1. Both moved to `--color-ring`, and §1.3 now names `edge-strong` as forbidden for focus.
- 2026-08-26 — **Both halves of the study screen now speak when empty.** The chat rail mapped messages with no fallback, so four of seven seeded studies opened into a void beside a canvas that *does* have a designed empty state — the state was even anticipated in code (`autoFocus={state.messages.length === 0}`). It gets a description of itself rather than a second copy of the canvas's invitation, since a topic-launched lesson fills the canvas with nobody having spoken. And the canvas's own invitation keyed off `blocks.length` alone, so a study where the learner had already written told them to "Send a message to begin"; it now drops that half once a conversation exists.
- 2026-08-26 — **You cannot tell what is known from what is invented, so the canvas now says.** Spec §254 requires source-derived blocks to carry `source_refs` and supplemental general knowledge to be marked as such. The Composer produced the distinction and the frontend discarded it: `source_refs` appeared three times, all declaring or parsing, and no renderer read it, so model recall and grounded content looked identical. Two levels, one concept: a resting canvas-level line in the top bar's right side (empty on every standalone study until now, closing the "header feels empty" finding with the same element), and an on-demand lens that annotates **every** block. The resting line counts what the canvas cites, not what is attached — measured in a browser, counting attachments made it claim grounding the lens immediately contradicted. Rejected, with reasons: a per-block always-on badge (~95% of blocks would carry the same marker, indistinguishable from marking nothing); **a confidence indicator of any kind** — CHI 2024 found first-person uncertainty decreased agreement and increased accuracy, and a 2026 study found visual confidence cues improved subjective discrimination but amplified behavioral overreliance on incorrect output, so provenance ships and confidence never does; a colored chip (§1.1 makes chrome monochrome).
- 2026-08-26 — **A study is born `Untitled study` and takes its name from the first heading it teaches.** The old title was the first message truncated ("hey"), and a one-section lesson emitted no heading at all, so a standalone study had no identity anywhere: the top bar held one string and the canvas held none. **The title is chrome exactly once**, in the breadcrumb. A canvas-pane running head was built and then removed: its justification was that it survives scrolling, but the top bar persists too, and at 1200px of scroll both showed the identical string 14px apart. The canvas names itself with its own opening `heading` instead — which is what the compose brief's heading constraint exists to guarantee, and which is the fork the original task preferred. The empty state carries no title at all; it used to render the placeholder at 24px for the length of the wait.
- 2026-08-26 — **Blocks stop being click targets; a named gutter control replaces the hand cursor.** A whole-block `onClick` pinned on any click, so a text selection or a click on an unguarded in-block control pinned by accident, and no keyboard path to pinning existed. The control set is built as a column so the unconnected `revise_canvas` action can join it without re-laying out the block. The name states the outcome ("Ask about this"), not the mechanism ("Pin").
- 2026-07-19 — **Monochrome chrome.** Periwinkle accent removed from all chrome; accent tokens revalued to the white ramp; `--info` decoupled (content-only blue). Color = canvas content + semantic states only. (Linear reference; user judgment call: "blue feels off, maybe just white".)
- 2026-07-19 — **Library moves to a collapsible sidebar** (wordmark = home, New study, Recents, Topics, hover-trash + undo toast). Home becomes greeting + composer only.
- 2026-07-19 — **Unified composer** shared by Home and Study; boxed buttons and text buttons ("Begin", "Attach source", "Send") replaced by in-surface icon actions.
- 2026-07-19 — **Home greeting copy: "What would you like to learn?"** ("understand" was argued as the more differentiated word and declined in favor of the plainer question; revisit only if the copy round for the public site reopens it.)
- 2026-07-19 — **Topic page becomes a dashboard** (Linear project-overview pattern): header + progress strip + plan card with monochrome status icons + studies card. "Home"/"lost buttons" removed in favor of the sidebar.
- 2026-07-19 — **Study layout: canvas left, chat right; always split.** The chat-only→split morph is deleted; a canvas empty state ("preparing" / "send a message") replaces it. Top bar with breadcrumb + coverage replaces TopicStrip banner and in-rail header; "0/0 covered" banned.
- 2026-07-19 — **Newsreader bundled via Fontsource; lucide-react adopted** for icons (both new deps, justified in §1).
- 2026-07-19 — **Tutor progress becomes explicit.** Durable tool activity is restored on its assistant turn; contextual single-call labels and generic expandable multi-step traces use monochrome chrome. Private reasoning uses a quiet "Thinking" dot, while the pre-output wait uses three dots so the two states are not conflated.
- 2026-08-20 — **Study layout swapped: chat left, canvas right.** Reverses the sides decided on 2026-07-19 ("chat on the left is the better standard"). The drag math inverts with the panes: rail width is now measured from the left edge to the pointer. The stored `nebula.study.rail-width` still means "chat rail width %", so there is no migration; the 35/65 default and the 25–50% clamp are unchanged. A 340px floor is added under the rail, capped at 50% of the split so it cannot squeeze the canvas on a narrow window.
