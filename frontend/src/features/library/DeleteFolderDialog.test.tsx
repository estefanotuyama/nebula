import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { DeleteFolderDialog } from "./DeleteFolderDialog"

vi.mock("@/lib/api", () => ({
  apiFetch: vi.fn(),
}))

import { apiFetch } from "@/lib/api"
const mockApiFetch = vi.mocked(apiFetch)

const defaultProps = {
  folder: { id: "folder-1", name: "Lectures" },
  onOpenChange: vi.fn(),
  onDeleted: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("DeleteFolderDialog", () => {
  it("renders folder name in confirmation message", () => {
    render(<DeleteFolderDialog {...defaultProps} />)

    expect(screen.getByText("Delete folder")).toBeInTheDocument()
    expect(screen.getByText("Lectures")).toBeInTheDocument()
  })

  it("calls apiFetch and onDeleted on confirm", async () => {
    mockApiFetch.mockResolvedValueOnce(undefined)

    render(<DeleteFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Delete" }))

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith("/folders/folder-1", {
        method: "DELETE",
      })
      expect(defaultProps.onDeleted).toHaveBeenCalledWith("folder-1")
      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    })
  })

  it("shows error message on API failure", async () => {
    mockApiFetch.mockRejectedValueOnce(new Error("API error: 500"))

    render(<DeleteFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Delete" }))

    await waitFor(() => {
      expect(screen.getByText("API error: 500")).toBeInTheDocument()
    })

    expect(defaultProps.onDeleted).not.toHaveBeenCalled()
    expect(defaultProps.onOpenChange).not.toHaveBeenCalled()
  })

  it("calls onOpenChange(false) when Cancel is clicked", async () => {
    render(<DeleteFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    expect(defaultProps.onDeleted).not.toHaveBeenCalled()
  })

  it("does not render when folder is null", () => {
    render(<DeleteFolderDialog {...defaultProps} folder={null} />)

    expect(screen.queryByText("Delete folder")).not.toBeInTheDocument()
  })
})
