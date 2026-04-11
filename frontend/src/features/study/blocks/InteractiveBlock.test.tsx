import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { InteractiveBlock } from "./InteractiveBlock"

const baseBlock = {
  type: "interactive" as const,
  title: "Revenue Calculator",
  description: "Estimate monthly revenue",
  widget_type: "slider_chart" as const,
  config: {
    parameters: [
      {
        name: "Price",
        variable: "price",
        min: 10,
        max: 100,
        step: 5,
        default: 50,
      },
      {
        name: "Quantity",
        variable: "qty",
        min: 1,
        max: 1000,
        step: 1,
        default: 100,
      },
    ],
    outputs: [
      { label: "Revenue", expression: "price * qty", chart_type: null },
      { label: "Half Revenue", expression: "price * qty / 2", chart_type: null },
    ],
  },
  source_slides: [1, 2],
}

describe("InteractiveBlock", () => {
  it("renders title and description", () => {
    render(<InteractiveBlock block={baseBlock} />)

    expect(screen.getByText("Revenue Calculator")).toBeInTheDocument()
    expect(screen.getByText("Estimate monthly revenue")).toBeInTheDocument()
  })

  it("renders slider labels and default values", () => {
    render(<InteractiveBlock block={baseBlock} />)

    expect(screen.getByText("Price")).toBeInTheDocument()
    expect(screen.getByText("50")).toBeInTheDocument()
    expect(screen.getByText("Quantity")).toBeInTheDocument()
    expect(screen.getByText("100")).toBeInTheDocument()
  })

  it("renders output cards with computed values", () => {
    render(<InteractiveBlock block={baseBlock} />)

    expect(screen.getByText("Revenue")).toBeInTheDocument()
    // 50 * 100 = 5000
    expect(screen.getByText("5,000")).toBeInTheDocument()
    expect(screen.getByText("Half Revenue")).toBeInTheDocument()
    // 50 * 100 / 2 = 2500
    expect(screen.getByText("2,500")).toBeInTheDocument()
  })

  it("updates outputs when slider changes", () => {
    render(<InteractiveBlock block={baseBlock} />)

    const priceSlider = screen.getByRole("slider", { name: "Price" })
    fireEvent.change(priceSlider, { target: { value: "20" } })

    // 20 * 100 = 2000
    expect(screen.getByText("2,000")).toBeInTheDocument()
    // 20 * 100 / 2 = 1000
    expect(screen.getByText("1,000")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(<InteractiveBlock block={baseBlock} />)

    expect(screen.getByText("s.1")).toBeInTheDocument()
    expect(screen.getByText("s.2")).toBeInTheDocument()
  })
})
