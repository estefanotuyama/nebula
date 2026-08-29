import { render, screen } from "@testing-library/react";
import type { ComponentType } from "react";

import type { CanvasBlock } from "../types";
import { AnalogyBlock } from "./AnalogyBlock";
import { CalloutBlock } from "./CalloutBlock";
import { ChartBlock } from "./ChartBlock";
import { ComparisonBlock } from "./ComparisonBlock";
import { FormulaBlock } from "./FormulaBlock";
import { ImageBlock } from "./ImageBlock";
import { KeyPointsBlock } from "./KeyPointsBlock";
import { MisconceptionBlock } from "./MisconceptionBlock";
import { PlanBlock } from "./PlanBlock";
import { PredictRevealBlock } from "./PredictRevealBlock";
import { TableBlock } from "./TableBlock";
import { TimelineBlock } from "./TimelineBlock";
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

test("wide visual bodies break out without moving their titles", () => {
  const { container } = render(
    <ChartBlock
      block={block("chart", {
        title: "Accuracy",
        chart_type: "line",
        series: [{ label: "Trained", points: [{ x: 1, y: 0.6 }] }],
      })}
    />,
  );

  expect(container.firstElementChild).not.toHaveClass("canvas-visual-breakout");
  expect(container.querySelector(".canvas-visual-breakout-wide")).toHaveClass(BLOCK_CARD);
});

test.each([
  [
    "analogy",
    <AnalogyBlock
      block={block("analogy", {
        title: "Mapping",
        base_domain: "Keys",
        target_domain: "Mutexes",
        mappings: [{ base: "One owner", target: "One lock holder" }],
      })}
    />,
  ],
  [
    "misconception",
    <MisconceptionBlock
      block={block("misconception", { title: "A trap", wrong: "A", why_wrong: "B", correct: "C" })}
    />,
  ],
  [
    "timeline",
    <TimelineBlock
      block={block("timeline", {
        title: "Sequence",
        orientation: "horizontal",
        steps: [{ label: "One" }, { label: "Two" }],
      })}
    />,
  ],
  [
    "comparison",
    <ComparisonBlock
      block={block("comparison", {
        title: "Tradeoffs",
        layout: "cards",
        columns: [{ label: "A" }, { label: "B" }],
      })}
    />,
  ],
])("the %s columns respond to the canvas container, not viewport breakpoints", (name, element) => {
  const { container } = render(element);
  const columns = container.querySelector(".canvas-visual-breakout-wide, .analogy-grid");

  expect(columns).not.toBeNull();
  if (name !== "analogy") {
    expect(columns?.className).toContain("repeat(auto-fit");
  }
  expect(columns?.className).not.toMatch(/(?:md|lg):grid-cols/);
});

test("intrinsic tables and images can use more room without being stretched", () => {
  const { container: table } = render(
    <TableBlock block={block("table", { title: "Terms", columns: ["Term"], rows: [{ cells: ["Mutex"] }] })} />,
  );
  const { container: image } = render(
    <ImageBlock block={block("image", { url: "/diagram.png", alt_text: "Pipeline" })} />,
  );

  expect(table.querySelector(".canvas-visual-breakout-intrinsic")).not.toBeNull();
  expect(image.querySelector(".canvas-visual-breakout-intrinsic img")).not.toHaveClass("w-full");
});

test("worked-example takeaways and revealed answers use rules instead of nested cards", () => {
  const { unmount } = render(
    <WorkedExampleBlock block={block("worked_example", { title: "Example", subgoals: [], takeaway: "Keep the invariant." })} />,
  );
  const takeaway = screen.getByText("Keep the invariant.").closest("p");
  expect(takeaway).toHaveClass("border-t", "pt-4");
  expect(takeaway).not.toHaveClass("rounded-md", "bg-bg-elev");
  unmount();

  render(
    <PredictRevealBlock
      block={block("predict_reveal", { question: "What happens?", answer: "It releases." })}
      interaction={{
        event_id: "event-1",
        block_id: "predict_reveal-1",
        block_revision: 1,
        kind: "predict_reveal_flip",
        state: { revealed: true },
      }}
    />,
  );
  const answer = screen.getByText("It releases.").closest("div");
  expect(answer).toHaveClass("border-t", "pt-4");
  expect(answer).not.toHaveClass("rounded-md", "bg-bg-elev");
});
