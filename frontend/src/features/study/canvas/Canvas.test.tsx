import { render, screen, waitFor } from "@testing-library/react";
import { MotionGlobalConfig } from "framer-motion";

import { Canvas } from "./Canvas";
import type { CanvasBlock } from "../types";

MotionGlobalConfig.skipAnimations = true;

function textBlock(overrides: Partial<CanvasBlock> = {}): CanvasBlock {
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
    ...overrides,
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
      pinnedBlockId={null}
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

test("the block action is present when animations are disabled", () => {
  render(canvas([textBlock()]));

  expect(screen.getByRole("button", { name: "Ask about this" })).toBeInTheDocument();
});
