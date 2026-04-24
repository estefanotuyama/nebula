import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { RenameStudyDialog } from "./RenameStudyDialog"

vi.mock("@/lib/api", () => ({
  updateStudy: vi.fn(),
}))

import { updateStudy } from "@/lib/api"
const mockUpdateStudy = vi.mocked(updateStudy)

const defaultProps = {
  study: { id: "study-1", title: "Quantum Mechanics" },
  onOpenChange: vi.fn(),
  onRenamed: vi.fn(),
}

const stubStudyDetail = {
  id: "study-1",
  title: "Updated Title",
  summary: null,
  status: "ready",
  language: "en",
  source_filename: "lecture.pptx",
  total_slides: null,
  created_at: "",
  source_file_url: "",
  blocks: null,
  generated_at: null,
  updated_at: "",
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("RenameStudyDialog", () => {
  it("renders with pre-filled study title", () => {
    render(<RenameStudyDialog {...defaultProps} />)

    expect(screen.getByText("Rename study")).toBeInTheDocument()
    expect(screen.getByDisplayValue("Quantum Mechanics")).toBeInTheDocument()
  })

  it("disables Rename when title is cleared", async () => {
    render(<RenameStudyDialog {...defaultProps} />)

    const input = screen.getByDisplayValue("Quantum Mechanics")
    await userEvent.clear(input)

    expect(screen.getByRole("button", { name: "Rename" })).toBeDisabled()
  })

  it("calls updateStudy and onRenamed on successful submit", async () => {
    mockUpdateStudy.mockResolvedValueOnce(stubStudyDetail)

    render(<RenameStudyDialog {...defaultProps} />)

    const input = screen.getByDisplayValue("Quantum Mechanics")
    await userEvent.clear(input)
    await userEvent.type(input, "Updated Title")
    await userEvent.click(screen.getByRole("button", { name: "Rename" }))

    await waitFor(() => {
      expect(mockUpdateStudy).toHaveBeenCalledWith("study-1", { title: "Updated Title" })
      expect(defaultProps.onRenamed).toHaveBeenCalledWith("study-1", "Updated Title")
      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    })
  })

  it("shows error message on API failure", async () => {
    mockUpdateStudy.mockRejectedValueOnce(new Error("API error: 500"))

    render(<RenameStudyDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Rename" }))

    await waitFor(() => {
      expect(screen.getByText("API error: 500")).toBeInTheDocument()
    })

    expect(defaultProps.onRenamed).not.toHaveBeenCalled()
    expect(defaultProps.onOpenChange).not.toHaveBeenCalled()
  })

  it("calls onOpenChange(false) when Cancel is clicked", async () => {
    render(<RenameStudyDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    expect(defaultProps.onRenamed).not.toHaveBeenCalled()
  })

  it("does not render when study is null", () => {
    render(<RenameStudyDialog {...defaultProps} study={null} />)

    expect(screen.queryByText("Rename study")).not.toBeInTheDocument()
  })
})
