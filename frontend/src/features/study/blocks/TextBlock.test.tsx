import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { TextBlock } from "./TextBlock"

describe("TextBlock", () => {
  it("renders default style text", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "Some content here",
          style: "default",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Some content here")).toBeInTheDocument()
  })

  it("renders lead style text", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "Lead paragraph content",
          style: "lead",
          source_slides: [2],
        }}
      />
    )

    expect(screen.getByText("Lead paragraph content")).toBeInTheDocument()
  })

  it("renders markdown bold", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "This is **bold** text",
          style: "default",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("bold")).toBeInTheDocument()
  })

  it("renders markdown italic", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "This is *italic* text",
          style: "default",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("italic")).toBeInTheDocument()
  })

  it("renders markdown inline code", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "Use `code` here",
          style: "default",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("code")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <TextBlock
        block={{
          type: "text",
          content: "Content",
          style: "default",
          source_slides: [1, 2],
        }}
      />
    )

    expect(screen.getByText("s.1")).toBeInTheDocument()
    expect(screen.getByText("s.2")).toBeInTheDocument()
  })
})