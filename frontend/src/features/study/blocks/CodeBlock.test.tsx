import { render, screen, waitFor } from "@testing-library/react";

import type { CanvasBlock } from "../types";
import { CodeBlock } from "./CodeBlock";

function codeBlock(code: string, language = "python"): CanvasBlock {
  return {
    id: "code-1",
    position: 0,
    type: "code",
    revision: 1,
    status: "active",
    semantic_label: "Code",
    payload: { language, code, title: "Example", explanation: "Named parameters stay in order." },
    source_refs: [],
    degraded_from: null,
  };
}

const PYTHON = `def greet(name):\n    return "hello"`;

function tokenColors(container: HTMLElement): string[] {
  return [
    ...new Set(
      [...container.querySelectorAll(".shiki span[style]")].flatMap((span) => {
        const color = /(?:^|;)\s*color:\s*([^;]+)/.exec(span.getAttribute("style") ?? "")?.[1]?.trim();
        return color === undefined ? [] : [color];
      }),
    ),
  ];
}

// A later UX pass flattened every Shiki span to --fg with an !important override, so highlighted
// python was byte-identical to the plain-text fallback. Spec catalog requires syntax-highlighted
// code; UX.md §1.1 confines monochrome to chrome, not canvas content.
test("highlighted syntax uses more than one token color", async () => {
  const { container } = render(<CodeBlock block={codeBlock(PYTHON)} />);

  await waitFor(() => {
    expect(tokenColors(container).length).toBeGreaterThan(1);
  });
});

test("token colors are design tokens, not github-dark hex", async () => {
  const { container } = render(<CodeBlock block={codeBlock(PYTHON)} />);

  await waitFor(() => {
    expect(container.querySelector(".shiki")).not.toBeNull();
  });

  const colors = tokenColors(container);
  expect(colors.length).toBeGreaterThan(1);
  expect(colors.every((color) => color.startsWith("var(--"))).toBe(true);
  expect(container.querySelector("section")?.innerHTML).not.toMatch(/#[0-9a-fA-F]{3,8}/);
  // The flatten that caused this bug was `[&_span]:![color:var(--fg)]` on the highlighted well.
  // jsdom does not apply Tailwind, so token colors alone would not catch it coming back.
  expect(container.querySelector(".shiki")?.parentElement?.className).not.toMatch(
    /\[&_span\]:!\[color/,
  );
});

test("keeps the title, language, code, and explanation", () => {
  render(<CodeBlock block={codeBlock("print(1)")} />);

  expect(screen.getByText("Example")).toBeInTheDocument();
  expect(screen.getByText("python")).toBeInTheDocument();
  expect(screen.getByText("print(1)")).toBeInTheDocument();
  expect(screen.getByText("Named parameters stay in order.")).toBeInTheDocument();
});
