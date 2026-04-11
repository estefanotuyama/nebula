import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { KeyPointsBlock } from "./KeyPointsBlock"

describe("KeyPointsBlock", () => {
  it("renders with title", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: "Key Takeaways",
          items: [{ text: "First point", icon: "→" }],
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Key Takeaways")).toBeInTheDocument()
    expect(screen.getByText("First point")).toBeInTheDocument()
  })

  it("renders without title", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: null,
          items: [{ text: "Just items", icon: null }],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Just items")).toBeInTheDocument()
  })

  it("renders multiple items with icons", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: null,
          items: [
            { text: "First item", icon: "→" },
            { text: "Second item", icon: "→" },
            { text: "Third item", icon: "→" },
          ],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("First item")).toBeInTheDocument()
    expect(screen.getByText("Second item")).toBeInTheDocument()
    expect(screen.getByText("Third item")).toBeInTheDocument()
  })

  it("renders default icon when icon is null", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: null,
          items: [{ text: "Item with default icon", icon: null }],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Item with default icon")).toBeInTheDocument()
    expect(screen.getByText("·")).toBeInTheDocument()
  })

  it("limits to 7 items", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: null,
          items: Array.from({ length: 10 }, (_, i) => ({
            text: `Item ${i + 1}`,
            icon: "→",
          })),
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Item 1")).toBeInTheDocument()
    expect(screen.getByText("Item 7")).toBeInTheDocument()
    expect(screen.queryByText("Item 8")).not.toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <KeyPointsBlock
        block={{
          type: "key_points",
          title: null,
          items: [{ text: "Test", icon: "→" }],
          source_slides: [1, 2, 3],
        }}
      />
    )

    expect(screen.getByText("s.1")).toBeInTheDocument()
    expect(screen.getByText("s.2")).toBeInTheDocument()
    expect(screen.getByText("s.3")).toBeInTheDocument()
  })
})