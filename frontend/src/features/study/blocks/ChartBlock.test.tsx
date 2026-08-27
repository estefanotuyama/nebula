import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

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

const PARABOLA_POINTS = Array.from({ length: 25 }, (_, index) => {
  const x = -3 + index * 0.25;
  return { x, y: x ** 2 - 1 };
});

test.each(["line", "bar", "scatter"] as const)(
  "%s tooltip items use chrome, not Recharts default blue",
  async (chartType) => {
    const restoreResizeObserver = resizeObserverWithSize(640, 288);
    try {
      render(
        <ChartBlock
          block={chartBlock({
            title: "Parabola",
            chart_type: chartType,
            x_label: "x",
            y_label: "x squared minus one",
            series: [{ label: "y = x² - 1", points: PARABOLA_POINTS }],
          })}
        />,
      );

      const chart = screen.getByRole("img", { name: "Parabola" });
      await waitFor(() => {
        expect(chart.querySelectorAll(".recharts-cartesian-axis")).toHaveLength(2);
      });
      // Scatter tooltips bind to a symbol, not the plot surface.
      const hoverTarget =
        chartType === "scatter"
          ? chart.querySelector(".recharts-scatter-symbol")
          : chart.querySelector(".recharts-surface");
      expect(hoverTarget).not.toBeNull();
      fireEvent.mouseOver(hoverTarget!, { clientX: 200, clientY: 100 });

      await waitFor(() => {
        expect(chart.querySelector(".recharts-tooltip-item")).not.toBeNull();
      });
      const items = [...chart.querySelectorAll(".recharts-tooltip-item")];
      expect(items.length).toBeGreaterThan(0);
      for (const item of items) {
        expect(item).not.toHaveStyle({ color: "rgb(49, 130, 189)" });
        expect((item as HTMLElement).style.color.toLowerCase()).not.toBe("#3182bd");
        expect((item as HTMLElement).style.color).toBe("var(--fg)");
      }
    } finally {
      restoreResizeObserver();
    }
  },
);

function resizeObserverWithSize(width: number, height: number): () => void {
  const original = globalThis.ResizeObserver;
  globalThis.ResizeObserver = class ResizeObserverWithSize {
    constructor(private readonly callback: ResizeObserverCallback) {}

    observe(target: Element): void {
      this.callback(
        [{ contentRect: { height, width }, target } as ResizeObserverEntry],
        this as unknown as ResizeObserver,
      );
    }

    unobserve(): void {
      return;
    }

    disconnect(): void {
      return;
    }
  } as unknown as typeof ResizeObserver;
  return () => {
    globalThis.ResizeObserver = original;
  };
}
