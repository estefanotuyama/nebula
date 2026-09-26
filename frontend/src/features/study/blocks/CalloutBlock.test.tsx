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

test("renders markdown emphasis and a semantic list in the callout body", () => {
  const { container } = render(
    <CalloutBlock
      block={calloutBlock(
        "A **rollback** is not a `commit`.\n\n- never mix them",
      )}
    />,
  );

  expect(screen.getByText("rollback").tagName).toBe("STRONG");
  expect(screen.getByText("commit").tagName).toBe("CODE");
  expect(screen.getByRole("list")).toBeInTheDocument();
  expect(screen.getByRole("listitem")).toHaveTextContent("never mix them");
  expect(container).toHaveTextContent("never mix them");
});

function callout(variant: string): CanvasBlock {
  return {
    id: `callout-${variant}`,
    position: 0,
    type: "callout",
    revision: 1,
    status: "active",
    semantic_label: "Callout",
    payload: { title: "Locks", content: "One owner at a time.", variant },
    source_refs: [],
    degraded_from: null,
  };
}

test.each([
  ["definition", "Definition"],
  ["warning", "Watch out"],
  ["tip", "Tip"],
  ["example", "Example"],
])("the %s variant names itself on the block", (variant, label) => {
  render(<CalloutBlock block={callout(variant)} />);

  expect(screen.getByText(label)).toBeInTheDocument();
});
