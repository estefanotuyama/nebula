import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { CalloutBlock } from "./CalloutBlock"

describe("CalloutBlock", () => {
  it("renders definition variant", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "definition",
          title: "Definition",
          content: "A systematic approach",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getAllByText("Definition")).toHaveLength(2)
    expect(screen.getByText("A systematic approach")).toBeInTheDocument()
  })

  it("renders example variant", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "example",
          title: "Example",
          content: "For instance",
          source_slides: [2],
        }}
      />
    )

    expect(screen.getAllByText("Example")).toHaveLength(2)
  })

  it("renders tip variant", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "tip",
          title: "Tip",
          content: "Pro tip here",
          source_slides: [],
        }}
      />
    )

    expect(screen.getAllByText("Tip")).toHaveLength(2)
  })

  it("renders warning variant", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "warning",
          title: "Warning",
          content: "Be careful",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Watch out")).toBeInTheDocument()
  })

  it("renders info variant", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "info",
          title: "Info",
          content: "More info",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Note")).toBeInTheDocument()
  })

  it("renders without title", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "info",
          title: null,
          content: "Content only",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Content only")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <CalloutBlock
        block={{
          type: "callout",
          variant: "definition",
          title: "Test",
          content: "Test content",
          source_slides: [5],
        }}
      />
    )

    expect(screen.getByText("s.5")).toBeInTheDocument()
  })
})
