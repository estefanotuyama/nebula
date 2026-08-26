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

function headingBlock(): CanvasBlock {
  return {
    id: "block-3",
    position: 2,
    type: "heading",
    revision: 1,
    status: "active",
    semantic_label: "Heading",
    payload: { text: "A clear starting point", level: 1 },
    source_refs: [],
    degraded_from: null,
  };
}

function tableBlock(): CanvasBlock {
  return {
    id: "block-2",
    position: 1,
    type: "table",
    revision: 1,
    status: "active",
    semantic_label: "Table",
    payload: { columns: ["Term"], rows: [{ cells: ["Mutex"] }] },
    source_refs: [],
    degraded_from: null,
  };
}

function imageBlock(): CanvasBlock {
  return {
    id: "block-image",
    position: 3,
    type: "image",
    revision: 1,
    status: "active",
    semantic_label: "Image",
    payload: {
      url: "/diagram.png",
      alt_text: "A pipeline diagram",
      explanation: "The data flows left to right.",
    },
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

// The measure lives on the per-block shell the canvas lays out, so the assertion has to start from
// the canvas region rather than from the block's own markup.
function blockShell(text: string): HTMLElement {
  const section = screen.getByRole("region", { name: "Lesson canvas" });
  const shell = [...section.children].find((child) => child.textContent?.includes(text));
  if (!(shell instanceof HTMLElement)) {
    throw new Error(`no block shell containing ${text}`);
  }
  return shell;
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

// A 923px canvas pane put body prose at 100 characters per line and card text at 112, roughly half
// again the 45-75 band. The cap is on the prose shell, not on the pane, because a table, a diagram,
// a chart or a code listing is not read line by line and loses legibility when it is squeezed.
test("prose carries a bounded measure and a table keeps the pane", () => {
  render(canvas([textBlock(), tableBlock()]));

  expect(blockShell("A streamed explanation.")).toHaveClass("mx-auto", "w-full", "max-w-lg");
  expect(blockShell("Mutex")).not.toHaveClass("max-w-lg");
});

// Pictures were on the prose track because they are not in FULL_BLEED_TYPES, then stretched with
// w-full, so a real image was squeezed to 32rem and upscaled inside it. Width follows the drawing,
// capped by the pane; the measure is a rule about reading a line of text.
test("a picture is not squeezed into the prose measure", () => {
  render(canvas([textBlock(), imageBlock()]));

  expect(blockShell("A streamed explanation.")).toHaveClass("max-w-lg");
  expect(blockShell("The data flows left to right.")).not.toHaveClass("max-w-lg");
  expect(screen.getByRole("img", { name: "A pipeline diagram" })).toHaveClass("max-w-full");
  expect(screen.getByRole("img", { name: "A pipeline diagram" })).not.toHaveClass("w-full");
});

// All 45 gaps in the catalog study measured exactly 24px, so one value was the paragraph gap, the
// section gap and the heading gap at once -- while a paragraph's own leading is 29.25px, which left
// the largest type in the product separated from the section it opens by less air than sits between
// two lines of prose. The space above a block now says what that block belongs to.
test("the space above a block says what that block belongs to", () => {
  render(
    canvas([
      textBlock(),
      headingBlock(),
      textBlock({ id: "block-4", payload: { content: "What the heading names.", style: "body" } }),
      tableBlock(),
    ]),
  );

  expect(blockShell("A streamed explanation.").className).not.toMatch(/\bmt-/);
  expect(blockShell("A clear starting point")).toHaveClass("mt-12");
  expect(blockShell("What the heading names.")).toHaveClass("mt-3");
  expect(blockShell("Mutex")).toHaveClass("mt-6");
});
