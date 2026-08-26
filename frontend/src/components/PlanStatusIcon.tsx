import type { PlanItemState } from "@/features/study/types";

const STATE_LABEL: Record<PlanItemState, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  covered: "Covered",
};

// §5.4: monochrome plan-item status glyphs, shared by the topic dashboard and the plan flyout.
// SVG presentation attributes reject CSS var(), so color comes from Tailwind fill-/stroke- token classes.
// All three are painted from the fg ramp: the glyph is the only thing that reports the item's state,
// so §1.4's edge ramp cannot carry it (styles/tokens.test.ts).
export function PlanStatusIcon({ state }: { state: PlanItemState }) {
  return (
    <span aria-label={STATE_LABEL[state]} className="inline-flex shrink-0" role="img">
      <svg aria-hidden="true" fill="none" height="14" viewBox="0 0 14 14" width="14">
        {state === "not_started" ? (
          <circle className="stroke-fg-faint" cx="7" cy="7" r="5.5" strokeWidth="1.5" />
        ) : null}
        {state === "in_progress" ? (
          <>
            <circle className="stroke-fg" cx="7" cy="7" r="5.5" strokeWidth="1.5" />
            <path className="fill-fg" d="M7 1.5 A5.5 5.5 0 0 1 7 12.5 Z" />
          </>
        ) : null}
        {state === "covered" ? (
          <>
            <circle className="fill-fg-muted" cx="7" cy="7" r="6" />
            <path
              className="stroke-bg-deep"
              d="M4.4 7.2 6.1 8.9 9.7 5.2"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="1.6"
            />
          </>
        ) : null}
      </svg>
    </span>
  );
}
