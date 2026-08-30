import { render, screen, within } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { ChartBlock } from "./ChartBlock";

function chartBlock(payload: Record<string, unknown>): CanvasBlock {
  return {
    id: "chart-1",
    position: 0,
    type: "chart",
    revision: 1,
    status: "active",
    semantic_label: "Chart",
    payload,
    source_refs: [],
    degraded_from: null,
  };
}

const TWO_SERIES = {
  title: "Accuracy by epoch",
  chart_type: "line",
  x_label: "Epoch",
  y_label: "Accuracy",
  series: [
    { label: "Trained", points: [{ x: 1, y: 0.62 }, { x: 2, y: 0.81 }] },
    { label: "Baseline", points: [{ x: 1, y: 0.5 }, { x: 2, y: 0.5 }] },
  ],
};

test("names its series where they can be read without a hover", () => {
  render(<ChartBlock block={chartBlock(TWO_SERIES)} />);

  const legend = screen.getByRole("list", { name: "Chart series" });
  expect(within(legend).getByText("Trained")).toBeInTheDocument();
  expect(within(legend).getByText("Baseline")).toBeInTheDocument();
});

test("a single-series chart adds no legend, since its title already names the line", () => {
  render(
    <ChartBlock
      block={chartBlock({ ...TWO_SERIES, series: [TWO_SERIES.series[0]] })}
    />,
  );

  expect(screen.queryByRole("list", { name: "Chart series" })).not.toBeInTheDocument();
});

test("offers the plotted points as a table, so the chart reads non-visually", () => {
  render(<ChartBlock block={chartBlock(TWO_SERIES)} />);

  const table = screen.getByRole("table", { name: "Accuracy by epoch, plotted data" });
  expect(within(table).getByRole("columnheader", { name: "Epoch" })).toBeInTheDocument();
  expect(within(table).getByRole("columnheader", { name: "Trained" })).toBeInTheDocument();
  expect(within(table).getByRole("columnheader", { name: "Baseline" })).toBeInTheDocument();
  expect(within(table).getByRole("rowheader", { name: "2" })).toBeInTheDocument();
  expect(within(table).getByRole("cell", { name: "0.81" })).toBeInTheDocument();
});
