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

test("derives the frame size from the graph rather than a constant", () => {
  const short = planFlow(chain(3).nodes, chain(3).edges, "process", PANE_WIDTH);
  const tall = planFlow(chain(6).nodes, chain(6).edges, "process", PANE_WIDTH);

  // One rank of nodes plus the fit padding, against a six-rank column at the height cap whose
  // width is the node, not the pane.
  expect(short).toMatchObject({ frameHeight: 86, frameWidth: 690 });
  expect(tall).toMatchObject({ frameHeight: 640, frameWidth: 203 });
});

// The six-node catalog chain is a 176px-wide column. The frame used to report only a height, and
// the renderer stretched it with w-full, so the pane's leftover width (~82% at both review
// viewports) painted as an empty dot grid around a picture that did not need it.
test("sizes the frame to the drawing rather than stretching it across the pane", () => {
  const tall = planFlow(chain(6).nodes, chain(6).edges, "process", PANE_WIDTH);
  if (tall.kind !== "graph") {
    throw new Error("expected a drawable graph");
  }
  expect(tall.frameWidth).toBeLessThan(PANE_WIDTH / 2);

  const short = planFlow(chain(3).nodes, chain(3).edges, "process", PANE_WIDTH);
  if (short.kind !== "graph") {
    throw new Error("expected a drawable graph");
  }

  const { container } = render(<FlowBlock block={flowBlock()} />);
  const frame = container.querySelector(".react-flow")?.parentElement;
  expect(frame).not.toHaveClass("w-full");
  expect(frame?.style.width).toBe(`${short.frameWidth}px`);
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

test("renders the frame at the size the layout asked for", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  const frame = container.querySelector(".react-flow")?.parentElement;
  expect(frame?.style.height).toBe("86px");
  expect(frame?.style.width).toBe("690px");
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

// Measured at 1440x900 on the seeded catalog study, pointer over the diagram: eight wheel notches
// took the flow's scale 0.977 -> 0.500 while the canvas pane's scrollTop stayed at 1700, and all
// eight wheel events came back defaultPrevented -- which is why the page could not move. The dead
// zone was 841px wide in a 928px pane. Nothing here needs zooming: planFlow picks the scale and
// degrades to a summary when the pane cannot hold the drawing.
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

  // xyflow marks its pane `draggable` exactly when panOnDrag is on, so the class is the pan gesture.
  expect(container.querySelector(".react-flow__pane")).not.toHaveClass("draggable");
});

test("a picture carries no zoom controls", () => {
  const { container } = render(<FlowBlock block={flowBlock()} />);

  // With the wheel and the drag both off, a zoom button would enlarge a frame the reader cannot then
  // pan. Three focus stops that lead nowhere, on a canvas that spends exactly one per block.
  expect(container.querySelector(".react-flow__controls")).toBeNull();
});
