# Evaluation

Deterministic CI checks contracts: real-Postgres backend tests, frontend interaction tests, generated stream types, lint, types and a production build. CI cannot show whether it teaches well, so that was measured separately with real models, under a hard budget:

| Stage | What ran | Result |
| --- | --- | --- |
| Short cases | 12 development + 6 held-out conversations across six subject families ([Pydantic Evals dataset](../backend/evals/teaching_cases.json)) | Baseline 9/12 → 12/12 development and 6/6 held out after one general refinement (at `b16ab96`, judged by a separate model) |
| Long journeys | Agent-operated sessions: an agent plays the learner from fixed move briefs (5–9 moves each), seeing only learner-visible output, with real wrong answers, premise changes, visual revisions, reloads and continuation | Six development journeys, then repeated rounds on the hardest (economics). The recurring failure was traced to tool-level causes and fixed with the [revision protocol](../README.md#how-it-works) plus general prompt edits, with no subject-specific rules. An earlier reserved set (SQL, osmosis, poetry), run on a previous candidate, is retained |
| Reserved final set | Three new journeys (geometry, chemistry, conditional logic), briefs and rubric frozen before the candidate existed, opened only after freezing it | Review by a separate Claude Opus instance against the frozen rubric: **0 major defects (10 minor), all three ready to demonstrate** |

All requests go through the application's real services and a disposable database, with SDK retries off, no provider fallback and no paid judge. A shared ledger reserves a conservative cost before every request and never resets: 1,329 requests in total, **US$3.69 accounted against a US$4.50 ceiling**, including the reserve kept for one request whose charge is unknown. The usage-priced estimate is about US$0.67. Median turn time across the closure runs was 25 s (max 90 s), measured to a settled turn and including specialist and illustration work, which the harness settles sequentially. Learner-visible transcripts, block payloads, the independent review and costs are in [final-validation-2026-09-27.json](../backend/evals/artifacts/final-validation-2026-09-27.json); earlier stages are in [real-teaching-2026-09-26.json](../backend/evals/artifacts/real-teaching-2026-09-26.json), and setup, migration, browser and dependency checks in the [verification record](assets/verification.json). Failures are kept alongside the passing runs.

## The bug the long journeys found

The Tutor kept appending sections that contradicted the lesson instead of revising it. The traces showed why: it was inventing near-miss block UUIDs, getting rejected, then narrowing the edit and adding a new section.

Most of the fix was in the tool. `revise_canvas` became preview-then-commit: the first call returns the selected blocks and their neighbors without mutating anything, and the second commits an id-preserving rewrite. The learner's own message goes verbatim to the Composer as the objective. On canvases of up to 60 blocks, the tool schema offers the exact live block ids as an enum, so a near-miss id cannot be expressed.

In the six closure journeys the Tutor stopped appending contradicting sections: the economics canvas stayed at 7 blocks, where it had grown to 11 before. General prompt edits, with no subject-specific rules, landed in the same candidate.

## Reproduce it

Run `cd backend && uv run python -m evals.real_teaching --split development --database-url <disposable-db> --output-dir <dir> --ledger <path-outside-repo>`. It requires `OPENAI_API_KEY`, spends money, refuses provider fallback and only accepts the dedicated evaluation database. `--journey-name`, `--family` and `--initial-message` start an interactive journey whose learner moves are read from stdin.

## Known limits

- **Implicit premises can be dropped.** In the hardest economics case (a partly refundable ticket), a revision kept the correct forward cost but lost the implicit original payment and its sunk share.
- **Revision polish.** A revision can leave one stale heading or callout for a turn, and revised misconception blocks sometimes paraphrase a claim the learner never made.
- **Drawings are occasionally wrong.** A generated diagram can have a geometry error: one malformed pie sector in the closure runs, and an incorrect automaton in an earlier stage. The pie was redrawn correctly once the learner pointed it out.
- **Small samples.** Each journey ran once on one model (GPT-6 Luna). The closure conversations are mostly in Brazilian Portuguese, with one in English.
- **Agent-operated journeys are bounded evidence** about behavior. They do not prove that people learn.
