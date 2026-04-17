import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

vi.mock("katex", () => ({
  default: {
    renderToString: (latex: string) => `<span class="katex">${latex}</span>`,
  },
}))

import { FormulaBlock } from "./FormulaBlock"

describe("FormulaBlock", () => {
  it("renders LaTeX formula via KaTeX", () => {
    const { container } = render(
      <FormulaBlock
        block={{
          type: "formula",
          latex: "E = mc^2",
          description: null,
          variables: null,
          source_slides: [],
        }}
      />
    )

    const katexEl = container.querySelector(".katex")
    expect(katexEl).toBeInTheDocument()
    expect(katexEl?.textContent).toBe("E = mc^2")
  })

  it("renders description when provided", () => {
    render(
      <FormulaBlock
        block={{
          type: "formula",
          latex: "F = ma",
          description: "Newton's second law of motion",
          variables: null,
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Newton's second law of motion")).toBeInTheDocument()
  })

  it("renders variable symbols and meanings", () => {
    const { container } = render(
      <FormulaBlock
        block={{
          type: "formula",
          latex: "F = ma",
          description: null,
          variables: [
            { symbol: "F", meaning: "force" },
            { symbol: "m", meaning: "mass" },
            { symbol: "a", meaning: "acceleration" },
          ],
          source_slides: [],
        }}
      />
    )

    const katexEls = container.querySelectorAll(".katex")
    expect(katexEls.length).toBeGreaterThanOrEqual(4) // 1 formula + 3 variables
    expect(screen.getByText("force")).toBeInTheDocument()
    expect(screen.getByText("mass")).toBeInTheDocument()
  })

  it("omits optional fields when null", () => {
    const { container } = render(
      <FormulaBlock
        block={{
          type: "formula",
          latex: "x^2",
          description: null,
          variables: null,
          source_slides: [],
        }}
      />
    )

    expect(container.querySelectorAll("p")).toHaveLength(0)
  })

  it("renders source badge", () => {
    render(
      <FormulaBlock
        block={{
          type: "formula",
          latex: "a^2 + b^2 = c^2",
          description: null,
          variables: null,
          source_slides: [4],
        }}
      />
    )

    expect(screen.getByText("s.4")).toBeInTheDocument()
  })
})
