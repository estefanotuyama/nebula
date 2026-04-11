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

const toggleBlock = {
  type: "interactive" as const,
  title: "Compare Approaches",
  description: "Toggle between two options",
  widget_type: "toggle_comparison" as const,
  config: {
    option_a: { label: "Option A", content: "Content for A" },
    option_b: { label: "Option B", content: "Content for B" },
  },
  source_slides: [1],
}

describe("InteractiveBlock — toggle_comparison", () => {
  it("renders both option labels", () => {
    render(<InteractiveBlock block={toggleBlock} />)

    expect(screen.getByText("Option A")).toBeInTheDocument()
    expect(screen.getByText("Option B")).toBeInTheDocument()
  })

  it("shows option A content by default", () => {
    render(<InteractiveBlock block={toggleBlock} />)

    expect(screen.getByText("Content for A")).toBeInTheDocument()
  })

  it("toggles to option B on click", async () => {
    render(<InteractiveBlock block={toggleBlock} />)

    fireEvent.click(screen.getByText("Option B"))

    expect(screen.getByText("Content for B")).toBeInTheDocument()
  })
})

const inputOutputBlock = {
  type: "interactive" as const,
  title: "HTTP Status",
  description: "Enter a status code",
  widget_type: "input_output" as const,
  config: {
    input_label: "Status Code",
    input_type: "text" as const,
    options: null,
    cases: [
      { input_match: "200", output: "OK", explanation: "Success response" },
      { input_match: "404", output: "Not Found", explanation: "Resource missing" },
    ],
  },
  source_slides: [3],
}

describe("InteractiveBlock — input_output", () => {
  it("renders input and run button", () => {
    render(<InteractiveBlock block={inputOutputBlock} />)

    expect(screen.getByText("Status Code")).toBeInTheDocument()
    expect(screen.getByPlaceholderText("Enter a value...")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Run" })).toBeInTheDocument()
  })

  it("shows matched output after submit", async () => {
    render(<InteractiveBlock block={inputOutputBlock} />)

    fireEvent.change(screen.getByPlaceholderText("Enter a value..."), {
      target: { value: "200" },
    })
    fireEvent.click(screen.getByRole("button", { name: "Run" }))

    expect(screen.getByText("OK")).toBeInTheDocument()
    expect(screen.getByText("Success response")).toBeInTheDocument()
  })
})

const stepBlock = {
  type: "interactive" as const,
  title: "Bubble Sort",
  description: "Step through the algorithm",
  widget_type: "step_simulator" as const,
  config: {
    steps: [
      { state: "Initial", description: "Unsorted array", highlight: ["3", "1"] },
      { state: "Swap", description: "Compare and swap", highlight: ["1", "3"] },
      { state: "Done", description: "Array is sorted", highlight: [] },
    ],
  },
  source_slides: [5],
}

describe("InteractiveBlock — step_simulator", () => {
  it("renders first step", () => {
    render(<InteractiveBlock block={stepBlock} />)

    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument()
    expect(screen.getByText("Initial")).toBeInTheDocument()
    expect(screen.getByText("Unsorted array")).toBeInTheDocument()
  })

  it("renders highlight badges", () => {
    render(<InteractiveBlock block={stepBlock} />)

    expect(screen.getByText("3")).toBeInTheDocument()
    expect(screen.getByText("1")).toBeInTheDocument()
  })

  it("navigates with next and prev", () => {
    render(<InteractiveBlock block={stepBlock} />)

    fireEvent.click(screen.getByRole("button", { name: "Next" }))

    expect(screen.getByText("Step 2 of 3")).toBeInTheDocument()
    expect(screen.getByText("Swap")).toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "Prev" }))

    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument()
    expect(screen.getByText("Initial")).toBeInTheDocument()
  })

  it("disables prev on first step and next on last", () => {
    render(<InteractiveBlock block={stepBlock} />)

    expect(screen.getByRole("button", { name: "Prev" })).toBeDisabled()

    fireEvent.click(screen.getByRole("button", { name: "Next" }))
    fireEvent.click(screen.getByRole("button", { name: "Next" }))

    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled()
  })
})
