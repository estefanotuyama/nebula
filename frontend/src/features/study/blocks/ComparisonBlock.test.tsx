import { render, screen, within } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { ComparisonBlock } from "./ComparisonBlock";

test("the saved cost comparison keeps complete row headings and four aligned columns", () => {
  const block: CanvasBlock = {
    id: "cost-comparison",
    position: 0,
    type: "comparison",
    revision: 1,
    status: "active",
    semantic_label: "Three questions to keep separate",
    payload: {
      title: "Three questions to keep separate",
      layout: "table",
      columns: [
        { label: "Cost concept", items: [
          { dimension: "Question it answers", value: "What it means in the beach decision" },
          { dimension: "Beach example", value: "The nonrefundable parking pass was paid for already and cannot be recovered." },
        ] },
        { label: "Sunk cost", items: [
          { dimension: "Question it answers", value: "What cost is already locked in?" },
          { dimension: "Beach example", value: "The pass is a sunk cost: it does not change depending on whether you go now." },
        ] },
        { label: "Opportunity cost", items: [
          { dimension: "Question it answers", value: "What is the value of the best alternative use of your time?" },
          { dimension: "Beach example", value: "If staying home lets you do your most valuable alternative activity, the value of that activity is the opportunity cost of going to the beach." },
        ] },
        { label: "Marginal cost", items: [
          { dimension: "Question it answers", value: "What additional cost would going cause now?" },
          { dimension: "Beach example", value: "Fuel or a toll you would pay only if you drive to the beach is a marginal cost of going." },
        ] },
      ],
    },
    source_refs: [],
    degraded_from: null,
  };

  render(<ComparisonBlock block={block} />);

  expect(screen.getByRole("heading", { name: "Three questions to keep separate" })).toBeInTheDocument();
  const table = screen.getByRole("table");
  expect(within(table).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
    "", "Cost concept", "Sunk cost", "Opportunity cost", "Marginal cost",
  ]);
  expect(within(table).getAllByRole("rowheader").map((cell) => cell.textContent)).toEqual([
    "Question it answers", "Beach example",
  ]);
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(within(rows[2]).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
    "The nonrefundable parking pass was paid for already and cannot be recovered.",
    "The pass is a sunk cost: it does not change depending on whether you go now.",
    "If staying home lets you do your most valuable alternative activity, the value of that activity is the opportunity cost of going to the beach.",
    "Fuel or a toll you would pay only if you drive to the beach is a marginal cost of going.",
  ]);
});
