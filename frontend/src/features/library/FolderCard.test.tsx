import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { FolderCard } from "./FolderCard"

const defaultProps = {
  id: "folder-1",
  name: "2026",
  itemCount: 8,
  onClick: vi.fn(),
  onRename: vi.fn(),
  onDelete: vi.fn(),
}

describe("FolderCard", () => {
  it("renders folder name and item count", () => {
    render(<FolderCard {...defaultProps} />)

    expect(screen.getByText("2026")).toBeInTheDocument()
    expect(screen.getByText("8 items")).toBeInTheDocument()
  })

  it("uses singular 'item' for count of 1", () => {
    render(<FolderCard {...defaultProps} itemCount={1} />)

    expect(screen.getByText("1 item")).toBeInTheDocument()
  })

  it("calls onClick when clicked", async () => {
    const onClick = vi.fn()
    render(<FolderCard {...defaultProps} onClick={onClick} />)

    await userEvent.click(screen.getByText("2026"))
    expect(onClick).toHaveBeenCalledOnce()
  })

  it("renders a menu trigger button", () => {
    render(<FolderCard {...defaultProps} />)

    expect(screen.getByRole("button", { name: "Folder options" })).toBeInTheDocument()
  })

  it("does not navigate when menu trigger is clicked", async () => {
    const onClick = vi.fn()
    render(<FolderCard {...defaultProps} onClick={onClick} />)

    await userEvent.click(screen.getByRole("button", { name: "Folder options" }))
    expect(onClick).not.toHaveBeenCalled()
  })
})
