import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { StudyCard } from "./StudyCard"

describe("StudyCard", () => {
  const defaultProps = {
    title: "Database Normalization",
    summary: "Three normal forms and their application",
    totalSlides: 30,
    language: "en",
    createdAt: "2026-04-07T00:00:00Z",
    onClick: () => {},
  }

  it("renders title, summary, and metadata", () => {
    render(<StudyCard {...defaultProps} />)

    expect(screen.getByText("Database Normalization")).toBeInTheDocument()
    expect(
      screen.getByText("Three normal forms and their application")
    ).toBeInTheDocument()
    expect(screen.getByText("30 slides")).toBeInTheDocument()
    expect(screen.getByText("EN")).toBeInTheDocument()
    // Date may render as Apr 6 or Apr 7 depending on timezone
    expect(screen.getByText(/Apr \d/)).toBeInTheDocument()
  })

  it("renders 'Untitled' when title is null", () => {
    render(<StudyCard {...defaultProps} title={null} />)

    expect(screen.getByText("Untitled")).toBeInTheDocument()
  })

  it("omits slides when totalSlides is null", () => {
    render(<StudyCard {...defaultProps} totalSlides={null} />)

    expect(screen.queryByText(/slides/)).not.toBeInTheDocument()
  })

  it("calls onClick when clicked", async () => {
    const onClick = vi.fn()
    render(<StudyCard {...defaultProps} onClick={onClick} />)

    await userEvent.click(screen.getByText("Database Normalization"))
    expect(onClick).toHaveBeenCalledOnce()
  })
})
