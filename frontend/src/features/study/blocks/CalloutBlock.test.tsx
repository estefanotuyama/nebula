import { render, screen } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { CalloutBlock } from "./CalloutBlock";

function calloutBlock(content: string): CanvasBlock {
  return {
    id: "callout-1",
    position: 0,
    type: "callout",
    revision: 1,
    status: "active",
    semantic_label: "Callout",
    payload: { title: "Watch out", content, variant: "warning" },
    source_refs: [],
    degraded_from: null,
  };
}

test("renders inline markdown in the callout body and no block-level markdown", () => {
  const { container } = render(
    <CalloutBlock block={calloutBlock("A **rollback** is not a `commit`.\n\n- never mix them")} />,
  );

  expect(screen.getByText("rollback").tagName).toBe("STRONG");
  expect(screen.getByText("commit").tagName).toBe("CODE");
  expect(screen.queryByRole("list")).toBeNull();
  expect(container).toHaveTextContent("never mix them");
});
