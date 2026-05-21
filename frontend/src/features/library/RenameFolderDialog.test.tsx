import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { RenameFolderDialog } from "./RenameFolderDialog"

vi.mock("@/lib/api", () => ({
  apiFetch: vi.fn(),
}))

import { apiFetch } from "@/lib/api"
const mockApiFetch = vi.mocked(apiFetch)

const defaultProps = {
  folder: { id: "folder-1", name: "Lectures" },
  onOpenChange: vi.fn(),
  onRenamed: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("RenameFolderDialog", () => {
  it("renders with pre-filled folder name", () => {
    render(<RenameFolderDialog {...defaultProps} />)

    expect(screen.getByText("Rename folder")).toBeInTheDocument()
    expect(screen.getByDisplayValue("Lectures")).toBeInTheDocument()
  })

  it("disables Rename when name is cleared", async () => {
    render(<RenameFolderDialog {...defaultProps} />)

    const input = screen.getByDisplayValue("Lectures")
    await userEvent.clear(input)

    expect(screen.getByRole("button", { name: "Rename" })).toBeDisabled()
  })

  it("calls apiFetch and onRenamed on successful submit", async () => {
    const folder = { id: "folder-1", name: "Updated", parent_id: null, study_count: 0, subfolder_count: 0, created_at: "", updated_at: "" }
    mockApiFetch.mockResolvedValueOnce(folder)

    render(<RenameFolderDialog {...defaultProps} />)

    const input = screen.getByDisplayValue("Lectures")
    await userEvent.clear(input)
    await userEvent.type(input, "Updated")
    await userEvent.click(screen.getByRole("button", { name: "Rename" }))

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith("/folders/folder-1", {
        method: "PATCH",
        body: JSON.stringify({ name: "Updated" }),
      })
      expect(defaultProps.onRenamed).toHaveBeenCalledWith("folder-1", "Updated")
      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    })
  })

  it("shows error message on API failure", async () => {
    mockApiFetch.mockRejectedValueOnce(new Error("API error: 500"))

    render(<RenameFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Rename" }))

    await waitFor(() => {
      expect(screen.getByText("API error: 500")).toBeInTheDocument()
    })

    expect(defaultProps.onRenamed).not.toHaveBeenCalled()
    expect(defaultProps.onOpenChange).not.toHaveBeenCalled()
  })

  it("calls onOpenChange(false) when Cancel is clicked", async () => {
    render(<RenameFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    expect(defaultProps.onRenamed).not.toHaveBeenCalled()
  })

  it("does not render when folder is null", () => {
    render(<RenameFolderDialog {...defaultProps} folder={null} />)

    expect(screen.queryByText("Rename folder")).not.toBeInTheDocument()
  })
})
