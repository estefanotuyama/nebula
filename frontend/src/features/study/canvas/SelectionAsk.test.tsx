import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";

import { SelectionAsk } from "./SelectionAsk";

function Harness({ onAsk }: { onAsk: (blockId: string) => void }) {
  const pane = useRef<HTMLDivElement>(null);
  return (
    <div>
      <div ref={pane}>
        <p data-block-id="block-1">
          The SYN counts as one byte of sequence space.
        </p>
        <p data-block-id="block-2">So the next expected number is x + 1.</p>
      </div>
      <SelectionAsk onAsk={onAsk} paneRef={pane} />
    </div>
  );
}

function select(node: Node, start: number, end: number) {
  const range = document.createRange();
  range.setStart(node, start);
  range.setEnd(node, end);
  range.getBoundingClientRect = () => new DOMRect(100, 200, 80, 18);
  const selection = window.getSelection()!;
  selection.removeAllRanges();
  selection.addRange(range);
  fireEvent(document, new Event("selectionchange"));
}

test("selecting text inside one block offers to ask about that block", () => {
  const onAsk = vi.fn();
  render(<Harness onAsk={onAsk} />);
  expect(
    screen.queryByRole("button", { name: "Ask about this" }),
  ).not.toBeInTheDocument();

  select(screen.getByText(/SYN counts/).firstChild!, 4, 7);
  fireEvent.click(screen.getByRole("button", { name: "Ask about this" }));

  expect(onAsk).toHaveBeenCalledWith("block-1");
  expect(
    screen.queryByRole("button", { name: "Ask about this" }),
  ).not.toBeInTheDocument();
});

test("a selection spanning two blocks offers nothing", () => {
  render(<Harness onAsk={vi.fn()} />);
  const range = document.createRange();
  range.setStart(screen.getByText(/SYN counts/).firstChild!, 4);
  range.setEnd(screen.getByText(/next expected/).firstChild!, 6);
  const selection = window.getSelection()!;
  selection.removeAllRanges();
  selection.addRange(range);
  fireEvent(document, new Event("selectionchange"));

  expect(
    screen.queryByRole("button", { name: "Ask about this" }),
  ).not.toBeInTheDocument();
});

test("the close control dismisses the offer and clears the selection", () => {
  const onAsk = vi.fn();
  render(<Harness onAsk={onAsk} />);
  select(screen.getByText(/SYN counts/).firstChild!, 4, 7);

  fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));

  expect(onAsk).not.toHaveBeenCalled();
  expect(window.getSelection()?.isCollapsed ?? true).toBe(true);
  expect(
    screen.queryByRole("button", { name: "Ask about this" }),
  ).not.toBeInTheDocument();
});

test("Escape dismisses the offer", () => {
  render(<Harness onAsk={vi.fn()} />);
  select(screen.getByText(/SYN counts/).firstChild!, 4, 7);

  fireEvent.keyDown(document, { key: "Escape" });

  expect(
    screen.queryByRole("button", { name: "Ask about this" }),
  ).not.toBeInTheDocument();
});
