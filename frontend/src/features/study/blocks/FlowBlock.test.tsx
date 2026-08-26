import { render } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";

import { FlowBlock } from "./FlowBlock";
import { planFlow } from "./flowLayout";
import type { CanvasBlock } from "../types";

// The canvas pane on a 1440px window with the chat rail at its default 35%. jsdom lays nothing out,
// so every fit below is measured against a stated pane rather than a real one.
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

test("lays a six-node chain out top-down, where left-to-right is illegible", () => {
  const { edges, nodes } = chain(6);

  // 1376x52 laid out LR, which fits this pane only at 0.67; 176x632 laid out TB, which fits at 0.96.
  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toMatchObject({
    direction: "TB",
    kind: "graph",
  });
});

test("keeps a hierarchy top-down even where left-to-right fits better", () => {
  const { edges, nodes } = fanOut();

  // Direction is semantic here, not a fit decision: the same graph as a process goes LR below.
  expect(planFlow(nodes, edges, "hierarchy", PANE_WIDTH)).toMatchObject({
    direction: "TB",
    frameHeight: 178,
    kind: "graph",
  });
});

test("falls back to the summary when no direction reaches the legible floor", () => {
  const { edges, nodes } = chain(8);

  // 1856x52 LR fits at 0.49, 176x864 TB at 0.70. Both are below 0.8, so the chain is a list.
  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toEqual({ kind: "summary" });
});

test("lays a fan-out left-to-right, where top-down is the tighter fit", () => {
  const { edges, nodes } = fanOut();

  // 1072x168 TB fits at 0.85; 416x452 LR fits whole, so LR wins on the same rule that sent the
  // six-node chain the other way.
  expect(planFlow(nodes, edges, "process", PANE_WIDTH)).toMatchObject({
    direction: "LR",
    frameHeight: 486,
    kind: "graph",
  });
});

test("derives the frame height from the graph rather than a constant", () => {
  const short = planFlow(chain(3).nodes, chain(3).edges, "process", PANE_WIDTH);
  const tall = planFlow(chain(6).nodes, chain(6).edges, "process", PANE_WIDTH);

  // One rank of nodes plus the fit padding and the frame border, against a six-rank column at the
  // height cap.
  expect(short).toMatchObject({ frameHeight: 86 });
  expect(tall).toMatchObject({ frameHeight: 640 });
});

test("hands each node the direction, so its handles face the way the graph flows", () => {
  // Regression: handles were pinned Left/Right for the LR-only era. Once a chain lays out top-down
  // those handles draw every edge as an S-curve between two stacked nodes -- caught in a browser,
  // invisible to jsdom, which lays nothing out.
  const plan = planFlow(chain(6).nodes, chain(6).edges, "process", PANE_WIDTH);
  if (plan.kind !== "graph") {
    throw new Error("expected a drawable graph");
  }
  expect(plan.nodes.every((node) => node.data.direction === "TB")).toBe(true);
});

test("renders the frame at the height the layout asked for", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  const frame = container.querySelector(".react-flow")?.parentElement;
  expect(frame?.style.height).toBe("86px");
});

test("keeps flow nodes and edges out of the keyboard tab order", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  // Nothing in the graph is actionable (not draggable, not connectable), so focus stops on every
  // node and edge are pure noise -- measured at 11 extra stops for a six-node diagram, reading
  // "Edge from request to tutor". The nodes stay in the DOM so the content is still readable.
  const focusable = [...container.querySelectorAll(".react-flow__node, .react-flow__edge")].filter(
    (element) => element.getAttribute("tabindex") !== null && element.getAttribute("tabindex") !== "-1",
  );

  expect(focusable).toHaveLength(0);
  expect(container.querySelectorAll(".react-flow__node").length).toBeGreaterThan(0);
});
