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

test("preserves the saved teaching table as ordered, accessible data", () => {
  const content =
    "“Given B” means keep only the B cases. The denominator is the number left after that filter—not the original total.\n\n| Group | Count |\n|---|---:|\n| Tested positive (given) | 5 |\n| Both positive and ill | 4 |\n\nSo, P(ill | positive) = 4/5. Ask: “Among which group?” The answer is the denominator.";

  render(<TextBlock block={textBlock(content)} />);

  const table = screen.getByRole("table");
  expect(
    screen.getAllByRole("columnheader").map((cell) => cell.textContent),
  ).toEqual(["Group", "Count"]);
  expect(table.querySelectorAll("tbody tr")).toHaveLength(2);
  expect(screen.getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
    "Tested positive (given)",
    "5",
    "Both positive and ill",
    "4",
  ]);
  const before = screen.getByText(/The denominator is the number left/);
  const after = screen.getByText(/So, P\(ill \| positive\) = 4\/5/);
  expect(before.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(table.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("keeps each saved literal bullet line visible without inventing list semantics", () => {
  const content =
    "Confira os percursos completos, começando sempre em q₀:\n\n• 001: q₀ → q₁ → q₂ → q₃. Termina em q₃, então é aceita.\n• 10010: q₀ → q₀ → q₁ → q₂ → q₃ → q₃. A sequência contém 001 e termina em q₃, então é aceita.\n• 0101: q₀ → q₁ → q₀ → q₁ → q₀. Não contém 001 e termina em q₀, então é rejeitada.\n\nPara decidir qualquer palavra, percorra uma transição por símbolo e verifique o estado ao final. Só q₃ aceita.";

  render(<TextBlock block={textBlock(content)} />);

  expect(screen.queryByRole("list")).toBeNull();
  expect(screen.getByText(/• 001: q₀/).textContent).toContain(
    "• 001: q₀ → q₁ → q₂ → q₃. Termina em q₃, então é aceita.\n• 10010:",
  );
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

test("does not load markdown images or render headings and code fences as canvas structure", () => {
  const { container } = render(
    <TextBlock
      block={textBlock(
        "## Not a canvas heading\n\n![remote](https://example.com/image.png)\n\n```js\nalert(1)\n```",
      )}
    />,
  );

  expect(screen.queryByRole("heading")).toBeNull();
  expect(screen.queryByRole("img")).toBeNull();
  expect(container.querySelector("pre")).toBeNull();
  expect(screen.getByText("alert(1)")).toBeInTheDocument();
  expect(screen.getByText(/Not a canvas heading/)).toBeInTheDocument();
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
