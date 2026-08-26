import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { FlowBlock } from "./FlowBlock";
import type { CanvasBlock } from "../types";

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
