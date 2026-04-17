import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

// Mock shiki so the hook always returns null (fallback to plain text)
vi.mock("shiki", () => ({
  codeToHtml: vi.fn().mockRejectedValue(new Error("mocked")),
}))

import { CodeBlock } from "./CodeBlock"

describe("CodeBlock", () => {
  it("renders code content", () => {
    render(
      <CodeBlock
        block={{
          type: "code",
          language: "python",
          code: "print('hello')",
          title: null,
          explanation: null,
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("print('hello')")).toBeInTheDocument()
  })

  it("renders language badge", () => {
    render(
      <CodeBlock
        block={{
          type: "code",
          language: "javascript",
          code: "const x = 1",
          title: null,
          explanation: null,
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("javascript")).toBeInTheDocument()
  })

  it("renders title when provided", () => {
    render(
      <CodeBlock
        block={{
          type: "code",
          language: "python",
          code: "x = 1",
          title: "Variable Assignment",
          explanation: null,
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Variable Assignment")).toBeInTheDocument()
  })

  it("renders explanation when provided", () => {
    render(
      <CodeBlock
        block={{
          type: "code",
          language: "python",
          code: "x = 1",
          title: null,
          explanation: "This assigns 1 to x",
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText(/This assigns 1 to x/)).toBeInTheDocument()
  })

  it("omits title and explanation when null", () => {
    const { container } = render(
      <CodeBlock
        block={{
          type: "code",
          language: "python",
          code: "pass",
          title: null,
          explanation: null,
          source_slides: [],
        }}
      />
    )

    expect(container.querySelectorAll("p")).toHaveLength(0)
  })

  it("renders source badge", () => {
    render(
      <CodeBlock
        block={{
          type: "code",
          language: "python",
          code: "pass",
          title: null,
          explanation: null,
          source_slides: [3],
        }}
      />
    )

    expect(screen.getByText("s.3")).toBeInTheDocument()
  })
})
