import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { ComparisonBlock } from "./ComparisonBlock"

describe("ComparisonBlock", () => {
  it("renders cards layout", () => {
    render(
      <ComparisonBlock
        block={{
          type: "comparison",
          title: "Comparison",
          layout: "cards",
          columns: [
            { label: "Option A", color: "green", items: [{ dimension: "Cost", value: "$100" }] },
            { label: "Option B", color: "amber", items: [{ dimension: "Cost", value: "$200" }] },
          ],
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Comparison")).toBeInTheDocument()
    expect(screen.getByText("Option A")).toBeInTheDocument()
    expect(screen.getByText("Option B")).toBeInTheDocument()
    expect(screen.getAllByText("Cost")).toHaveLength(2)
  })

  it("renders table layout", () => {
    render(
      <ComparisonBlock
        block={{
          type: "comparison",
          title: null,
          layout: "table",
          columns: [
            { label: "Col A", color: "cyan", items: [{ dimension: "Dim 1", value: "Val 1" }] },
            { label: "Col B", color: null, items: [{ dimension: "Dim 1", value: "Val 2" }] },
          ],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Col A")).toBeInTheDocument()
    expect(screen.getByText("Col B")).toBeInTheDocument()
    expect(screen.getByText("Dim 1")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <ComparisonBlock
        block={{
          type: "comparison",
          title: null,
          layout: "cards",
          columns: [{ label: "Test", color: null, items: [] }],
          source_slides: [3, 5],
        }}
      />
    )

    expect(screen.getByText("s.3")).toBeInTheDocument()
    expect(screen.getByText("s.5")).toBeInTheDocument()
  })
})