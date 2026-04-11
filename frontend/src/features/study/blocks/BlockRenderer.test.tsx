import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { BlockRenderer } from "./BlockRenderer"

describe("BlockRenderer", () => {
  it("renders heading block", () => {
    render(
      <BlockRenderer
        block={{
          type: "heading",
          level: 1,
          text: "Test Heading",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Test Heading")).toBeInTheDocument()
  })

  it("renders text block", () => {
    render(
      <BlockRenderer
        block={{
          type: "text",
          content: "Test text",
          style: "default",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Test text")).toBeInTheDocument()
  })

  it("renders callout block", () => {
    render(
      <BlockRenderer
        block={{
          type: "callout",
          variant: "info",
          title: "Info",
          content: "Callout content",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Info")).toBeInTheDocument()
    expect(screen.getByText("Callout content")).toBeInTheDocument()
  })

  it("renders key_points block", () => {
    render(
      <BlockRenderer
        block={{
          type: "key_points",
          title: "Key Points",
          items: [{ text: "Point one", icon: "→" }],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Key Points")).toBeInTheDocument()
    expect(screen.getByText("Point one")).toBeInTheDocument()
  })

  it("renders image_ref block", () => {
    render(
      <BlockRenderer
        block={{
          type: "image_ref",
          slide_number: 1,
          image_index: 0,
          alt_text: "Diagram",
          explanation: "Shows the flow",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Diagram")).toBeInTheDocument()
    expect(screen.getByText("Shows the flow")).toBeInTheDocument()
  })

  it("renders quiz block", () => {
    render(
      <BlockRenderer
        block={{
          type: "quiz",
          question: "What is 1+1?",
          quiz_type: "multiple_choice",
          options: ["1", "2", "3"],
          correct_answer: "2",
          explanation: "Math.",
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("What is 1+1?")).toBeInTheDocument()
  })

  it("renders nothing for unknown type", () => {
    const { container } = render(
      <BlockRenderer
        // @ts-expect-error - testing unknown type
        block={{
          type: "unknown_type",
          data: "test",
        }}
      />
    )

    expect(container.firstChild).toBeNull()
  })
})