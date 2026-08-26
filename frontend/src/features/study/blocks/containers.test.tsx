import { render } from "@testing-library/react";
import type { ComponentType } from "react";

import type { CanvasBlock } from "../types";
import { AnalogyBlock } from "./AnalogyBlock";
import { CalloutBlock } from "./CalloutBlock";
import { ChartBlock } from "./ChartBlock";
import { FormulaBlock } from "./FormulaBlock";
import { IllustrationBlock } from "./IllustrationBlock";
import { KeyPointsBlock } from "./KeyPointsBlock";
import { PlanBlock } from "./PlanBlock";
import { PredictRevealBlock } from "./PredictRevealBlock";
import { WorkedExampleBlock } from "./WorkedExampleBlock";
import { BLOCK_CARD } from "./containers";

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

// Every block whose card is filled from the surface ramp, figure and prose alike. Measured across the
// seeded catalog before this rule existed: identical #17171b fill, identical 10px radius, four of them
// carrying a 1px hairline and six not, with three padding recipes (20/16, 20/20, 16/16) across the set
// and no property that predicted which a block got.
const NEUTRAL_CARDS: [string, ComponentType<{ block: CanvasBlock }>, Record<string, unknown>][] = [
  ["callout", CalloutBlock, { title: "Core idea", content: "A model predicts.", variant: "definition" }],
  ["key_points", KeyPointsBlock, { title: "Keep in view", items: [{ text: "One" }] }],
  ["analogy", AnalogyBlock, { title: "Locks", source_domain: "Keys", target_domain: "Mutexes" }],
  ["predict_reveal", PredictRevealBlock, { question: "What happens?", answer: "It releases." }],
  ["worked_example", WorkedExampleBlock, { title: "Two-phase locking", steps: [] }],
  ["formula", FormulaBlock, { latex: "a^2", explanation: "A square." }],
  ["plan", PlanBlock, { title: "Learning plan", status: "draft", items: [] }],
  [
    "chart",
    ChartBlock,
    {
      title: "Accuracy",
      chart_type: "line",
      x_label: "Epoch",
      y_label: "Accuracy",
      series: [{ label: "Trained", points: [{ x: 1, y: 0.6 }] }],
    },
  ],
  [
    "illustration",
    IllustrationBlock,
    {
      title: "Diffusion",
      alt_text: "Particles spreading",
      svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect class="ill-panel" width="10" height="10"/></svg>',
    },
  ],
];

test.each(NEUTRAL_CARDS)("the %s block takes the one neutral card recipe", (type, Renderer, payload) => {
  const { container } = render(<Renderer block={block(type, payload)} />);

  expect(container.firstElementChild).toHaveAttribute("class", BLOCK_CARD);
});

// The rule's one exception, stated as a test so it stays an exception: a card whose fill is at or
// below the canvas step has no elevation to read, so the hairline is the only boundary it has.
test("the card recipe is a fill and a padding, never a border", () => {
  expect(BLOCK_CARD).not.toMatch(/\bborder\b/);
  expect(BLOCK_CARD).toContain("bg-surface");
});
