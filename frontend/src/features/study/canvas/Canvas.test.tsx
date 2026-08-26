import { render, screen, waitFor } from "@testing-library/react";
import { MotionGlobalConfig } from "framer-motion";

import { Canvas } from "./Canvas";
import type { CanvasBlock } from "../types";

MotionGlobalConfig.skipAnimations = true;

function textBlock(): CanvasBlock {
  return {
    id: "block-1",
    position: 0,
    type: "text",
    revision: 1,
    status: "active",
    semantic_label: "Text",
    payload: { content: "A streamed explanation.", style: "lead" },
    source_refs: [],
    degraded_from: null,
  };
}

const noop = () => Promise.resolve();

function canvas(blocks: CanvasBlock[]) {
  return (
    <Canvas
      blocks={blocks}
      interactions={[]}
      onAcceptPlan={noop}
      onPinBlock={() => undefined}
      onSubmitInteraction={noop}
      showProvenance={false}
      sources={[]}
    />
  );
}

function entranceWrapper(): HTMLElement {
  const wrapper = screen.getByText("A streamed explanation.").closest('[style*="opacity"]');
  if (!(wrapper instanceof HTMLElement)) {
    throw new Error("block entrance wrapper missing");
  }
  return wrapper;
}

// Regression (phase 9 deferral): the block entrance must not depend on an animation frame, so a
// block already present on mount rests fully visible synchronously — no rAF-driven tween to settle.
test("a block present on mount renders at its resting opacity synchronously", () => {
  render(canvas([textBlock()]));
  expect(entranceWrapper().style.opacity).toBe("1");
});

test("a streamed-in block reaches its resting opacity on a timer, not an animation frame", async () => {
  const { rerender } = render(canvas([]));
  rerender(canvas([textBlock()]));
  await waitFor(() => {
    expect(entranceWrapper().style.opacity).toBe("1");
  });
});

test("the canvas wraps long unbroken tokens for every block type", () => {
  render(canvas([textBlock()]));

  // Only TextBlock and CalloutBlock render through InlineMarkdown, so the other seventeen renderers
  // emit raw strings with no wrap guard and a long unbroken token overflows its box. Setting it once
  // on the container covers the whole catalog, including block types added later. jsdom does no
  // layout, so this asserts the mechanism; verified in a browser that code keeps white-space:pre and
  // is unaffected, KaTeX renders at normal height, and the canvas pane gains no horizontal scroll.
  expect(screen.getByRole("region", { name: "Lesson canvas" })).toHaveClass("wrap-anywhere");
});

// The gutter control must be a resting-layout element, not an animated one: with animations
// disabled it is already in the DOM, so no unrun frame can leave a block without its only pin path.
test("the block action is present when animations are disabled", () => {
  render(canvas([textBlock()]));

  expect(screen.getByRole("button", { name: "Ask about this" })).toBeInTheDocument();
});
