import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";

import { FlowBlock } from "./FlowBlock";
import { planFlow } from "./flowLayout";
import type { CanvasBlock } from "../types";

// jsdom does no layout, so flow planning uses an explicit pane width.
const PANE_WIDTH = 950;

function flowBlock(): CanvasBlock {
  return {
    id: "b1",
    revision: 1,
    type: "flow",
    payload: {
      title: "Request to canvas",
      flow_type: "process",
      nodes: [
        { id: "a", label: "Learner request" },
        { id: "b", label: "Tutor" },
        { id: "c", label: "Composer" },
      ],
      edges: [
        { source: "a", target: "b" },
        { source: "b", target: "c" },
      ],
    },
  } as unknown as CanvasBlock;
}

function chain(count: number) {
  return {
    edges: Array.from({ length: count - 1 }, (_, index) => ({
      source: `n${index}`,
      target: `n${index + 1}`,
    })),
    nodes: Array.from({ length: count }, (_, index) => ({
      id: `n${index}`,
      label: `Step ${index + 1}`,
    })),
  };
}

function fanOut() {
  const children = ["a", "b", "c", "d", "e"];
  return {
    edges: children.map((id) => ({ source: "root", target: id })),
    nodes: [
      { id: "root", label: "Root" },
      ...children.map((id) => ({ id, label: `Child ${id}` })),
    ],
  };
}

beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, "clientWidth", {
    configurable: true,
    value: PANE_WIDTH,
  });
});

afterEach(() => {
  Reflect.deleteProperty(HTMLElement.prototype, "clientWidth");
});

test("summarizes a legible but pathologically narrow and tall flow", () => {
  const { edges, nodes } = chain(6);

  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toEqual({ kind: "summary" });
});

test("keeps the pathological tower summarized when the canvas itself is narrow", () => {
  const { edges, nodes } = chain(6);

  expect(planFlow(nodes, edges, "process", 343)).toEqual({ kind: "summary" });
});

test("the fallback exposes its labeled relationships as a list", () => {
  Object.defineProperty(HTMLElement.prototype, "clientWidth", {
    configurable: true,
    value: 100,
  });
  render(
    <FlowBlock
      block={{
        ...flowBlock(),
        payload: {
          title: "Decision flow",
          flow_type: "process",
          nodes: [
            { id: "start", label: "Start" },
            { id: "decision", label: "Decision" },
            { id: "left", label: "Branch A" },
            { id: "right", label: "Branch B" },
          ],
          edges: [
            { source: "start", target: "decision", label: "next" },
            { source: "decision", target: "left", label: "yes" },
            { source: "decision", target: "right", label: "no" },
            { source: "right", target: "start", label: "retry" },
          ],
        },
      }}
    />,
  );

  const summary = screen.getByRole("list", { name: "Flow relationships" });
  expect(
    within(summary).getByRole("listitem", { name: "Start leads to Decision: next" }),
  ).toHaveTextContent("Start → Decision — next");
  expect(
    within(summary).getByRole("listitem", { name: "Decision leads to Branch A: yes" }),
  ).toBeInTheDocument();
  expect(
    within(summary).getByRole("listitem", { name: "Decision leads to Branch B: no" }),
  ).toBeInTheDocument();
  expect(
    within(summary).getByRole("listitem", { name: "Branch B leads to Start: retry" }),
  ).toBeInTheDocument();
});

test("keeps a hierarchy top-down even where left-to-right fits better", () => {
  const { edges, nodes } = fanOut();

  expect(planFlow(nodes, edges, "hierarchy", PANE_WIDTH)).toMatchObject({
    direction: "TB",
    frameHeight: 178,
    kind: "graph",
  });
});

test("falls back to the summary when no direction reaches the legible floor", () => {
  const { edges, nodes } = chain(8);

  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toEqual({ kind: "summary" });
});

test("lays a fan-out left-to-right, where top-down is the tighter fit", () => {
  const { edges, nodes } = fanOut();

  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toMatchObject({
    direction: "LR",
    frameHeight: 486,
    kind: "graph",
  });
});

test("derives the frame size from the graph rather than a constant", () => {
  const short = planFlow(chain(3).nodes, chain(3).edges, "process", PANE_WIDTH);
  const broad = planFlow(fanOut().nodes, fanOut().edges, "process", PANE_WIDTH);

  expect(short).toMatchObject({ frameHeight: 86, frameWidth: 690 });
  expect(broad).toMatchObject({ frameHeight: 486, kind: "graph" });
});

test("sizes the frame to the drawing rather than stretching it across the pane", () => {
  const short = planFlow(chain(3).nodes, chain(3).edges, "process", PANE_WIDTH);
  if (short.kind !== "graph") {
    throw new Error("expected a drawable graph");
  }

  const { container } = render(<FlowBlock block={flowBlock()} />);
  const frame = container.querySelector(".react-flow")?.parentElement;
  expect(frame).not.toHaveClass("w-full");
  expect(frame).toHaveClass("mx-auto");
  expect(frame?.style.width).toBe(`${short.frameWidth}px`);
});

test("hands each node the direction, so its handles face the way the graph flows", () => {
  const plan = planFlow(fanOut().nodes, fanOut().edges, "hierarchy", PANE_WIDTH);
  if (plan.kind !== "graph") {
    throw new Error("expected a drawable graph");
  }
  expect(plan.nodes.every((node) => node.data.direction === "TB")).toBe(true);
});

test("renders the frame at the size the layout asked for", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  const frame = container.querySelector(".react-flow")?.parentElement;
  expect(frame?.style.height).toBe("86px");
  expect(frame?.style.width).toBe("690px");
});

test("keeps flow nodes and edges out of the keyboard tab order", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  const focusable = [...container.querySelectorAll(".react-flow__node, .react-flow__edge")].filter(
    (element) => element.getAttribute("tabindex") !== null && element.getAttribute("tabindex") !== "-1",
  );

  expect(focusable).toHaveLength(0);
  expect(container.querySelectorAll(".react-flow__node").length).toBeGreaterThan(0);
});

test("a wheel over the diagram scrolls the lesson instead of zooming the picture", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);
  const pane = container.querySelector(".react-flow__pane");
  if (pane === null) {
    throw new Error("flow pane missing");
  }

  const wheel = new WheelEvent("wheel", { bubbles: true, cancelable: true, deltaY: 120 });
  pane.dispatchEvent(wheel);

  expect(wheel.defaultPrevented).toBe(false);
});

test("dragging across the diagram selects text instead of panning it", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  expect(container.querySelector(".react-flow__pane")).not.toHaveClass("draggable");
});

test("a picture carries no zoom controls", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  expect(container.querySelector(".react-flow__controls")).toBeNull();
});
