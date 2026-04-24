import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { DeleteStudyDialog } from "./DeleteStudyDialog"

vi.mock("@/lib/api", () => ({
  deleteStudy: vi.fn(),
}))

import { deleteStudy } from "@/lib/api"
const mockDeleteStudy = vi.mocked(deleteStudy)

const defaultProps = {
  study: { id: "study-1", title: "Quantum Mechanics" },
  onOpenChange: vi.fn(),
  onDeleted: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("DeleteStudyDialog", () => {
  it("renders study title in confirmation message", () => {
    render(<DeleteStudyDialog {...defaultProps} />)

    expect(screen.getByText("Delete study")).toBeInTheDocument()
    expect(screen.getByText("Quantum Mechanics")).toBeInTheDocument()
  })

  it("calls deleteStudy and onDeleted on confirm", async () => {
    mockDeleteStudy.mockResolvedValueOnce(undefined)

    render(<DeleteStudyDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Delete" }))

    await waitFor(() => {
      expect(mockDeleteStudy).toHaveBeenCalledWith("study-1")
      expect(defaultProps.onDeleted).toHaveBeenCalledWith("study-1")
      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    })
  })

  it("shows error message on API failure", async () => {
    mockDeleteStudy.mockRejectedValueOnce(new Error("API error: 500"))

    render(<DeleteStudyDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Delete" }))

    await waitFor(() => {
      expect(screen.getByText("API error: 500")).toBeInTheDocument()
    })

    expect(defaultProps.onDeleted).not.toHaveBeenCalled()
    expect(defaultProps.onOpenChange).not.toHaveBeenCalled()
  })

  it("calls onOpenChange(false) when Cancel is clicked", async () => {
    render(<DeleteStudyDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    expect(defaultProps.onDeleted).not.toHaveBeenCalled()
  })

  it("does not render when study is null", () => {
    render(<DeleteStudyDialog {...defaultProps} study={null} />)

    expect(screen.queryByText("Delete study")).not.toBeInTheDocument()
  })
})
