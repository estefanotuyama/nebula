import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import type { CanvasBlock } from "../types";
import { FormulaBlock } from "./FormulaBlock";

function formula(latex: string): CanvasBlock {
  return {
    id: "formula-1",
    position: 0,
    type: "formula",
    revision: 1,
    status: "active",
    semantic_label: "Formula",
    payload: { latex, variables: [] },
    source_refs: [],
    degraded_from: null,
  };
}

const rows = (container: HTMLElement) => container.querySelectorAll("math mtr").length;

test("a chain of formulas gets one line per step, keeping short companions together", () => {
  const { container } = render(
    <FormulaBlock
      block={formula(
        String.raw`Q=XW_Q,\quad K=XW_K,\qquad A=\operatorname{softmax}\!\left(\frac{QK^{\mathsf T}}{\sqrt{d_k}}\right),\qquad Y=AV`,
      )}
    />,
  );

  expect(rows(container)).toBe(3);
  expect(container.querySelector(".katex-error")).toBeNull();
});

test("spacing inside a group and an authored layout are left alone", () => {
  const inside = render(<FormulaBlock block={formula(String.raw`\left(a\qquad b\right)`)} />);
  expect(rows(inside.container)).toBeLessThanOrEqual(1);
  expect(inside.container.querySelector(".katex-error")).toBeNull();

  const authored = render(
    <FormulaBlock block={formula(String.raw`\begin{aligned}a&=b\qquad c\\ d&=e\end{aligned}`)} />,
  );
  expect(rows(authored.container)).toBe(2);
});
