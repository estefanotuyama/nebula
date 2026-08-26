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

// The backend declares four variants and the renderer wrote all four to data-variant and styled none
// of them: measured on the seeded catalog, `tip` and `definition` came back byte-identical -- same
// rgb(23, 23, 27) fill, same 1px rgba(255,255,255,0.09) hairline, same 16px/20px padding. A callout
// the tutor marks `warning` looked exactly like one it marks `example`.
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

test("the four variants do not render identically", () => {
  const rendered = ["definition", "warning", "tip", "example"].map((variant) => {
    const { container } = render(<CalloutBlock block={callout(variant)} />);
    const eyebrow = container.querySelector("aside > p");
    return `${eyebrow?.textContent}/${eyebrow?.className}`;
  });

  expect(new Set(rendered).size).toBe(4);
});

// A callout the tutor marks `warning` is the lesson pointing at a trap, and §1.1 reserves amber for
// "the software broke". The misconception block already took the rose content ramp for this reason.
test("a content warning never wears the system's amber", () => {
  const { container } = render(<CalloutBlock block={callout("warning")} />);

  expect(container.querySelector('[class*="warning"]')).toBeNull();
});
