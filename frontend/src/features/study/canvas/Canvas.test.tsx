import { render, screen } from "@testing-library/react";

import { Canvas } from "./Canvas";
import type { CanvasBlock } from "../types";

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

function arrival(text: string): HTMLElement | null {
  return screen.getByText(text).closest<HTMLElement>('[data-arrival="new"]');
}

test("a block present when the study loaded renders at rest", () => {
  render(canvas([textBlock()]));
  expect(arrival("A streamed explanation.")).toBeNull();
});

test("a block rises only on its first appearance; a revision gets a wash without rising again", () => {
  const loaded = textBlock();
  const { rerender } = render(canvas([loaded]));
  const streamed = later("block-2", "Arrived later.");
  rerender(canvas([loaded, streamed]));

  expect(arrival("A streamed explanation.")).toBeNull();
  expect(arrival("Arrived later.")).not.toBeNull();

  rerender(
    canvas([
      { ...loaded, revision: 2, payload: { content: "A revised explanation.", style: "lead" } },
      { ...streamed, revision: 2, payload: { content: "Revised later.", style: "lead" } },
    ]),
  );
  expect(arrival("A revised explanation.")).toBeNull();
  expect(arrival("Revised later.")).toBeNull();
  expect(screen.getByText("A revised explanation.").closest("[data-arrival]")).toHaveAttribute(
    "data-arrival",
    "revised",
  );
});

test("an illustration redraw enters neither while pending nor when its drawing lands", () => {
  const drawing = (revision: number, status: CanvasBlock["status"]): CanvasBlock => ({
    id: "illustration-1",
    position: 0,
    type: "illustration",
    revision,
    status,
    semantic_label: "Diffusion",
    payload: {
      title: "Diffusion",
      alt_text: "Particles spreading out",
      svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>',
    },
    source_refs: [],
    degraded_from: null,
  });
  const { rerender } = render(canvas([drawing(1, "active")]));

  rerender(canvas([drawing(2, "pending")]));
  expect(screen.getByRole("img", { name: "Particles spreading out" }).closest("[data-arrival]")).toBeNull();

  rerender(canvas([drawing(3, "active")]));
  expect(screen.getByRole("img", { name: "Particles spreading out" }).closest("[data-arrival]")).toBeNull();
});

test("a drawing lands inside the frame its placeholder held, under the same title", () => {
  const illustration = (revision: number, status: CanvasBlock["status"], svg: string | null): CanvasBlock => ({
    ...textBlock({ id: "illustration-1", type: "illustration", revision, status }),
    payload: { title: "Diffusion", alt_text: "Particles spreading out", svg },
  });
  const { container, rerender } = render(canvas([]));

  rerender(canvas([illustration(1, "pending", null)]));
  const title = screen.getByRole("heading", { name: "Diffusion" });
  const frame = container.querySelector(".illustration-frame");
  expect(frame).toContainElement(screen.getByRole("status"));

  rerender(
    canvas([
      illustration(
        2,
        "active",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>',
      ),
    ]),
  );
  // The same nodes stay mounted, which is what lets the frame ease instead of jumping.
  expect(screen.getByRole("heading", { name: "Diffusion" })).toBe(title);
  expect(container.querySelector(".illustration-frame")).toBe(frame);
  expect(frame).toContainElement(screen.getByRole("img", { name: "Particles spreading out" }));
  expect(screen.queryByRole("status")).toBeNull();
});

test("an arriving block is readable without its entrance animation running", () => {
  const { rerender } = render(canvas([]));
  rerender(canvas([textBlock()]));

  const text = screen.getByText("A streamed explanation.");
  expect(arrival("A streamed explanation.")).not.toBeNull();
  // Entrances are CSS that end on the resting state; no inline style may hold content hidden.
  for (let node: HTMLElement | null = text; node !== null; node = node.parentElement) {
    expect(node.style.opacity).not.toBe("0");
    expect(node.style.visibility).not.toBe("hidden");
  }
});

test("the first blocks of a study that loaded empty enter as new", () => {
  render(
    <Canvas
      blocks={[textBlock()]}
      interactions={[]}
      loadedBlocks={[]}
      onPinBlock={() => undefined}
      onSubmitInteraction={noop}
      pinnedBlockId={null}
      showProvenance={false}
      sources={[]}
    />,
  );
  expect(arrival("A streamed explanation.")).not.toBeNull();
});

test("blocks arriving together stagger, and a later arrival starts its own batch", () => {
  const loaded = textBlock();
  const { rerender } = render(canvas([loaded]));
  rerender(canvas([loaded, later("block-2", "Second."), later("block-3", "Third.")]));

  expect(arrival("Second.")?.style.animationDelay).toBe("0ms");
  expect(arrival("Third.")?.style.animationDelay).toBe("140ms");

  rerender(
    canvas([loaded, later("block-2", "Second."), later("block-3", "Third."), later("block-4", "Fourth.")]),
  );
  expect(arrival("Third.")?.style.animationDelay).toBe("140ms");
  expect(arrival("Fourth.")?.style.animationDelay).toBe("0ms");
});

function later(id: string, content: string): CanvasBlock {
  return textBlock({ id, payload: { content, style: "lead" } });
}

test("the block action is present when animations are disabled", () => {
  render(canvas([textBlock()]));

  expect(screen.getByRole("button", { name: "Ask about this" })).toBeInTheDocument();
});
