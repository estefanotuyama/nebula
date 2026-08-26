import { render, screen } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { KeyPointsBlock } from "./KeyPointsBlock";

function keyPointsBlock(items: string[]): CanvasBlock {
  return {
    id: "key-points-1",
    position: 0,
    type: "key_points",
    revision: 1,
    status: "active",
    semantic_label: "Key points",
    payload: { title: "Key points", items: items.map((text) => ({ text })) },
    source_refs: [],
    degraded_from: null,
  };
}

// The compose brief tells the model that inline emphasis is fine in every block's text, so a
// renderer that prints the raw string shows the learner the asterisks instead. The product's own
// seed data trips this: "Atomicity is about *partial* work never being visible".
test("renders a key point's inline emphasis instead of its asterisks", () => {
  render(
    <KeyPointsBlock
      block={keyPointsBlock(["Atomicity is about *partial* work never being visible"])}
    />,
  );

  expect(screen.getByText("partial").tagName).toBe("EM");
  expect(screen.queryByText(/\*partial\*/)).toBeNull();
});

test("renders inline code in a key point", () => {
  render(<KeyPointsBlock block={keyPointsBlock(["Wrap the writes in `BEGIN`"])} />);

  expect(screen.getByText("BEGIN").tagName).toBe("CODE");
});
