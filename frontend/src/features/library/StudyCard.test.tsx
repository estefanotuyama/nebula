import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { StudyCard } from "./StudyCard"

const defaultProps = {
  id: "study-1",
  title: "Database Normalization",
  summary: "Three normal forms and their application",
  totalSlides: 30,
  language: "en",
  createdAt: "2026-04-07T00:00:00Z",
  onClick: vi.fn(),
  onRename: vi.fn(),
  onDelete: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("StudyCard", () => {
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

  it("calls onClick when the card body is clicked", async () => {
    render(<StudyCard {...defaultProps} />)

    await userEvent.click(screen.getByText("Database Normalization"))
    expect(defaultProps.onClick).toHaveBeenCalledOnce()
  })

  it("opens dropdown with Rename and Delete items on ellipsis click", async () => {
    render(<StudyCard {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Study options" }))

    await waitFor(() => {
      expect(screen.getByText("Rename")).toBeInTheDocument()
      expect(screen.getByText("Delete")).toBeInTheDocument()
    })
  })

  it("calls onRename with id and title when Rename is clicked", async () => {
    render(<StudyCard {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Study options" }))
    await userEvent.click(await screen.findByText("Rename"))

    expect(defaultProps.onRename).toHaveBeenCalledWith("study-1", "Database Normalization")
  })

  it("calls onDelete with id and title when Delete is clicked", async () => {
    render(<StudyCard {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Study options" }))
    await userEvent.click(await screen.findByText("Delete"))

    expect(defaultProps.onDelete).toHaveBeenCalledWith("study-1", "Database Normalization")
  })

  it("does not call onClick when the dropdown trigger is clicked", async () => {
    render(<StudyCard {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Study options" }))

    expect(defaultProps.onClick).not.toHaveBeenCalled()
  })
})
