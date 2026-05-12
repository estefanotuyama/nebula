import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { FolderTile } from "./FolderTile"

const defaultProps = {
    id: "folder-1",
    name: "2026",
    itemCount: 8,
    onClick: vi.fn(),
    onRename: vi.fn(),
    onDelete: vi.fn(),
}

describe("FolderTile", () => {
    it("renders folder name and zero-padded item count", () => {
        render(<FolderTile {...defaultProps} />)

        expect(screen.getByText("2026")).toBeInTheDocument()
        expect(screen.getByText(/08\s+studies/)).toBeInTheDocument()
    })

    it("uses singular 'study' for count of 1", () => {
        render(<FolderTile {...defaultProps} itemCount={1} />)

        expect(screen.getByText(/01\s+study$/)).toBeInTheDocument()
    })

    it("calls onClick when clicked", async () => {
        const onClick = vi.fn()
        render(<FolderTile {...defaultProps} onClick={onClick} />)

        await userEvent.click(screen.getByText("2026"))
        expect(onClick).toHaveBeenCalledOnce()
    })

    it("renders a menu trigger button", () => {
        render(<FolderTile {...defaultProps} />)

        expect(
            screen.getByRole("button", { name: "Folder options" }),
        ).toBeInTheDocument()
    })

    it("does not navigate when menu trigger is clicked", async () => {
        const onClick = vi.fn()
        render(<FolderTile {...defaultProps} onClick={onClick} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Folder options" }),
        )
        expect(onClick).not.toHaveBeenCalled()
    })

    it("calls onRename without navigating when Rename is clicked", async () => {
        const onClick = vi.fn()
        render(<FolderTile {...defaultProps} onClick={onClick} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Folder options" }),
        )
        await userEvent.click(await screen.findByText("Rename"))

        await waitFor(() =>
            expect(defaultProps.onRename).toHaveBeenCalledWith("folder-1", "2026"),
        )
        expect(onClick).not.toHaveBeenCalled()
    })

    it("calls onDelete without navigating when Delete is clicked", async () => {
        const onClick = vi.fn()
        render(<FolderTile {...defaultProps} onClick={onClick} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Folder options" }),
        )
        await userEvent.click(await screen.findByText("Delete"))

        await waitFor(() =>
            expect(defaultProps.onDelete).toHaveBeenCalledWith("folder-1", "2026"),
        )
        expect(onClick).not.toHaveBeenCalled()
    })
})
