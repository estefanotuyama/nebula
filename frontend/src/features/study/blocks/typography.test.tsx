import { render, screen } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { AnalogyBlock } from "./AnalogyBlock";
import { CalloutBlock } from "./CalloutBlock";
import { ChartBlock } from "./ChartBlock";
import { ComparisonBlock } from "./ComparisonBlock";
import { HeadingBlock } from "./HeadingBlock";
import { IllustrationBlock } from "./IllustrationBlock";
import { KeyPointsBlock } from "./KeyPointsBlock";
import { MisconceptionBlock } from "./MisconceptionBlock";
import { PredictRevealBlock } from "./PredictRevealBlock";
import { QuizBlock } from "./QuizBlock";
import { TableBlock } from "./TableBlock";
import { TimelineBlock } from "./TimelineBlock";
import { WorkedExampleBlock } from "./WorkedExampleBlock";
import { BLOCK_EYEBROW, BLOCK_SUBTITLE, BLOCK_TITLE } from "./typography";

const TITLE = "The one shared tier";

function block(type: string, payload: Record<string, unknown>): CanvasBlock {
  return {
    id: `${type}-1`,
    position: 0,
    type,
    revision: 1,
    status: "active",
    semantic_label: type,
    payload,
    source_refs: [],
    degraded_from: null,
  };
}

// Two diagrams sat two tiers apart (flow 24px serif, chart 16px sans) and so did two tables
// (comparison 24px serif, table 16px sans), with the same-role serif titles themselves split across
// 24px and 20px. Membership in a tier was not derivable from anything, which is what this pins.
const TITLED = [
  ["analogy", <AnalogyBlock block={block("analogy", { title: TITLE })} />],
  ["callout", <CalloutBlock block={block("callout", { title: TITLE, content: "c" })} />],
  ["chart", <ChartBlock block={block("chart", { title: TITLE, series: [] })} />],
  ["comparison", <ComparisonBlock block={block("comparison", { title: TITLE, columns: [] })} />],
  [
    "illustration",
    <IllustrationBlock block={block("illustration", { title: TITLE, alt_text: "a" })} />,
  ],
  ["key_points", <KeyPointsBlock block={block("key_points", { title: TITLE, items: [] })} />],
  ["misconception", <MisconceptionBlock block={block("misconception", { title: TITLE })} />],
  [
    "predict_reveal",
    <PredictRevealBlock block={block("predict_reveal", { question: TITLE, answer: "a" })} />,
  ],
  [
    "quiz",
    <QuizBlock block={block("quiz", { question: TITLE, quiz_type: "open", options: [] })} />,
  ],
  ["table", <TableBlock block={block("table", { title: TITLE, columns: [], rows: [] })} />],
  ["timeline", <TimelineBlock block={block("timeline", { title: TITLE, steps: [] })} />],
  [
    "worked_example",
    <WorkedExampleBlock block={block("worked_example", { title: TITLE, subgoals: [] })} />,
  ],
] as const;

test.each(TITLED)("the %s block's title resolves through the shared tier", (_type, element) => {
  render(element);

  expect(screen.getByRole("heading", { name: TITLE })).toHaveClass(BLOCK_TITLE);
});

test("a block title never ties with the lesson's own headings", () => {
  // The document outline is the canvas's only hierarchy, so its smallest step still outranks the
  // name of a block. text-2xl and text-2xl were the same 24px.
  render(<HeadingBlock block={block("heading", { text: "Section", level: 3 })} />);

  expect(screen.getByRole("heading", { name: "Section" })).not.toHaveClass(BLOCK_TITLE);
});

// Three sizes and two trackings for one job: 11px/0.14em in chrome, text-xs/tracking-wide on block
// eyebrows, text-sm/tracking-wide on worked-example step labels, all in one viewport.
const EYEBROWS = [
  ["analogy", "Analogy", <AnalogyBlock block={block("analogy", { title: TITLE })} />],
  [
    "misconception",
    "Common misconception",
    <MisconceptionBlock block={block("misconception", { title: TITLE })} />,
  ],
  [
    "predict_reveal",
    "Predict then reveal",
    <PredictRevealBlock block={block("predict_reveal", { question: TITLE, answer: "a" })} />,
  ],
  [
    "quiz",
    "Check yourself",
    <QuizBlock block={block("quiz", { question: TITLE, quiz_type: "open", options: [] })} />,
  ],
] as const;

test.each(EYEBROWS)("the %s block's eyebrow resolves through the shared tier", (_type, label, element) => {
  render(element);

  expect(screen.getByText(label)).toHaveClass(BLOCK_EYEBROW);
});

// UX.md 7.4: a subgoal names a part inside the block, so it is a subtitle. Eyebrow is a fixed
// kind-word the renderer supplies, never model text.
test("a worked-example subgoal is a subtitle", () => {
  render(
    <WorkedExampleBlock
      block={block("worked_example", { title: TITLE, subgoals: [{ label: "Step one", steps: [] }] })}
    />,
  );

  expect(screen.getByText("Step one")).toHaveClass(BLOCK_SUBTITLE);
});
