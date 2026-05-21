import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi, beforeEach } from "vitest"

import { NewFolderDialog } from "./NewFolderDialog"

vi.mock("@/lib/api", () => ({
  apiFetch: vi.fn(),
}))

import { apiFetch } from "@/lib/api"
const mockApiFetch = vi.mocked(apiFetch)

const defaultProps = {
  open: true,
  onOpenChange: vi.fn(),
  parentId: null,
  onCreated: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe("NewFolderDialog", () => {
  it("renders title, input, and buttons when open", () => {
    render(<NewFolderDialog {...defaultProps} />)

    expect(screen.getByText("New folder")).toBeInTheDocument()
    expect(screen.getByPlaceholderText("Folder name")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Create" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument()
  })

  it("disables Create when name is empty", () => {
    render(<NewFolderDialog {...defaultProps} />)

    expect(screen.getByRole("button", { name: "Create" })).toBeDisabled()
  })

  it("enables Create when name has content", async () => {
    render(<NewFolderDialog {...defaultProps} />)

    await userEvent.type(screen.getByPlaceholderText("Folder name"), "Lectures")

    expect(screen.getByRole("button", { name: "Create" })).toBeEnabled()
  })

  it("calls apiFetch and onCreated on successful submit", async () => {
    const folder = { id: "1", name: "Lectures", parent_id: null, study_count: 0, subfolder_count: 0, created_at: "", updated_at: "" }
    mockApiFetch.mockResolvedValueOnce(folder)

    render(<NewFolderDialog {...defaultProps} parentId="folder-42" />)

    await userEvent.type(screen.getByPlaceholderText("Folder name"), "Lectures")
    await userEvent.click(screen.getByRole("button", { name: "Create" }))

    await waitFor(() => {
      expect(mockApiFetch).toHaveBeenCalledWith("/folders", {
        method: "POST",
        body: JSON.stringify({ name: "Lectures", parent_id: "folder-42" }),
      })
      expect(defaultProps.onCreated).toHaveBeenCalledWith(folder)
      expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    })
  })

  it("shows error message and stays open on API failure", async () => {
    mockApiFetch.mockRejectedValueOnce(new Error("API error: 500"))

    render(<NewFolderDialog {...defaultProps} />)

    await userEvent.type(screen.getByPlaceholderText("Folder name"), "Lectures")
    await userEvent.click(screen.getByRole("button", { name: "Create" }))

    await waitFor(() => {
      expect(screen.getByText("API error: 500")).toBeInTheDocument()
    })

    expect(defaultProps.onCreated).not.toHaveBeenCalled()
    expect(defaultProps.onOpenChange).not.toHaveBeenCalled()
  })

  it("calls onOpenChange(false) when Cancel is clicked", async () => {
    render(<NewFolderDialog {...defaultProps} />)

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(defaultProps.onOpenChange).toHaveBeenCalledWith(false)
    expect(defaultProps.onCreated).not.toHaveBeenCalled()
  })
})
