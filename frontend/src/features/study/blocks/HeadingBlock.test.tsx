import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { HeadingBlock } from "./HeadingBlock"

describe("HeadingBlock", () => {
  it("renders level 1 heading", () => {
    render(
      <HeadingBlock
        block={{
          type: "heading",
          level: "1",
          text: "Main Title",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Main Title")).toBeInTheDocument()
  })

  it("renders level 2 heading", () => {
    render(
      <HeadingBlock
        block={{
          type: "heading",
          level: 2,
          text: "Section Title",
          source_slides: [1, 2],
        }}
      />
    )

    expect(screen.getByText("Section Title")).toBeInTheDocument()
  })

  it("renders level 3 heading", () => {
    render(
      <HeadingBlock
        block={{
          type: "heading",
          level: 3,
          text: "Subsection",
          source_slides: [3],
        }}
      />
    )

    expect(screen.getByText("Subsection")).toBeInTheDocument()
  })

  it("renders source badge for single slide", () => {
    render(
      <HeadingBlock
        block={{
          type: "heading",
          level: "1",
          text: "Title",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("s.1")).toBeInTheDocument()
  })

  it("renders source badges for multiple slides", () => {
    render(
      <HeadingBlock
        block={{
          type: "heading",
          level: "1",
          text: "Title",
          source_slides: [1, 2, 3],
        }}
      />
    )

    expect(screen.getByText("s.1")).toBeInTheDocument()
    expect(screen.getByText("s.2")).toBeInTheDocument()
    expect(screen.getByText("s.3")).toBeInTheDocument()
  })
})