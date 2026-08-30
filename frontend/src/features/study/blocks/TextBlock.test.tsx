import { render, screen } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { TextBlock } from "./TextBlock";

function textBlock(content: string, style?: "lead"): CanvasBlock {
  return {
    id: "text-1",
    position: 0,
    type: "text",
    revision: 1,
    status: "active",
    semantic_label: "Text",
    payload: style === undefined ? { content } : { content, style },
    source_refs: [],
    degraded_from: null,
  };
}

test("renders inline emphasis and inline code", () => {
  render(<TextBlock block={textBlock("A **bold** claim about `useMemo` here.")} />);

  expect(screen.getByText("bold").tagName).toBe("STRONG");
  expect(screen.getByText("useMemo").tagName).toBe("CODE");
});

test("keeps block-level markdown out of the canvas but keeps its words", () => {
  const { container } = render(
    <TextBlock block={textBlock("## Overview\n\nThe block catalog owns headings.")} />,
  );

  expect(screen.queryByRole("heading")).toBeNull();
  expect(container).toHaveTextContent("Overview");
  expect(container).toHaveTextContent("The block catalog owns headings.");
});

test("renders prose without markdown unchanged", () => {
  render(<TextBlock block={textBlock("Transactions group statements into one atomic unit.")} />);

  expect(
    screen.getByText("Transactions group statements into one atomic unit."),
  ).toBeInTheDocument();
});

test("never turns model-authored html into elements", () => {
  const { container } = render(
    <TextBlock
      block={textBlock('Careful with <img src=x onerror="alert(1)"> in notes.<script></script>')}
    />,
  );

  expect(screen.queryByRole("img")).toBeNull();
  expect(container.querySelector("script")).toBeNull();
  expect(container).toHaveTextContent("Careful with");
});

test("neutralizes a javascript url and opens real links safely", () => {
  render(
    <TextBlock
      block={textBlock("[run me](javascript:alert(1)) and [docs](https://example.com/guide)")}
    />,
  );

  expect(screen.getByText("run me").getAttribute("href")).not.toContain("javascript:");
  expect(screen.queryByRole("link", { name: "run me" })).toBeNull();

  const link = screen.getByRole("link", { name: "docs" });
  expect(link).toHaveAttribute("href", "https://example.com/guide");
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
});
