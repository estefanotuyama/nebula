import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { GenerationProgress } from "./GenerationProgress"

describe("GenerationProgress", () => {
  it("renders progress message for non-generating steps", () => {
    render(
      <GenerationProgress
        progress={{ step: "parsing", progress: 30, message: "Extracting slides..." }}
      />,
    )

    expect(screen.getByText("Extracting slides...")).toBeInTheDocument()
    expect(screen.getByText("parsing")).toBeInTheDocument()
  })

  it("renders a thinking phrase during generating step", () => {
    render(
      <GenerationProgress
        progress={{ step: "generating", progress: 60, message: "Generating..." }}
      />,
    )

    // Should show a phrase from the list, not the progress message
    expect(screen.queryByText("Generating...")).not.toBeInTheDocument()
    // Should show the pulsing dots
    expect(screen.getByTestId("thinking-dots")).toBeInTheDocument()
  })

  it("hides step label during generating", () => {
    render(
      <GenerationProgress
        progress={{ step: "generating", progress: 60, message: "Generating..." }}
      />,
    )

    expect(screen.queryByText("generating")).not.toBeInTheDocument()
  })

  it("renders progress bar with correct width", () => {
    render(
      <GenerationProgress
        progress={{ step: "saving", progress: 95, message: "Saving..." }}
      />,
    )

    const statusDiv = screen.getByRole("status")
    const bar = statusDiv.querySelector("[style*='width']") as HTMLElement
    expect(bar.style.width).toBe("95%")
  })

  it("renders fallback when progress is null", () => {
    render(<GenerationProgress progress={null} />)

    expect(screen.getByText("Starting...")).toBeInTheDocument()
  })

  it("does not show dots for non-generating steps", () => {
    render(
      <GenerationProgress
        progress={{ step: "parsing", progress: 10, message: "Parsing..." }}
      />,
    )

    expect(screen.queryByTestId("thinking-dots")).not.toBeInTheDocument()
  })
})
