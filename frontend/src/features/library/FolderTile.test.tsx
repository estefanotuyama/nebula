import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { FolderTile } from "./FolderTile"

const defaultProps = {
    id: "folder-1",
    name: "2026",
    studyCount: 8,
    subfolderCount: 0,
    onClick: vi.fn(),
    onRename: vi.fn(),
    onDelete: vi.fn(),
}

describe("FolderTile", () => {
    it("renders folder name and zero-padded study count", () => {
        render(<FolderTile {...defaultProps} />)

        expect(screen.getByText("2026")).toBeInTheDocument()
        expect(screen.getByText(/08\s+studies/)).toBeInTheDocument()
    })

    it("uses singular 'study' for a study count of 1", () => {
        render(<FolderTile {...defaultProps} studyCount={1} />)

        expect(screen.getByText(/01\s+study$/)).toBeInTheDocument()
    })

    it("shows subfolder count when there are no studies but there are subfolders", () => {
        render(<FolderTile {...defaultProps} studyCount={0} subfolderCount={3} />)

        expect(screen.getByText(/03\s+subfolders/)).toBeInTheDocument()
    })

    it("prefers study count when both studies and subfolders are present", () => {
        render(<FolderTile {...defaultProps} studyCount={5} subfolderCount={2} />)

        expect(screen.getByText(/05\s+studies/)).toBeInTheDocument()
        expect(screen.queryByText(/subfolder/i)).not.toBeInTheDocument()
    })

    it("shows 'Empty' when the folder has no studies and no subfolders", () => {
        render(<FolderTile {...defaultProps} studyCount={0} subfolderCount={0} />)

        expect(screen.getByText(/empty/i)).toBeInTheDocument()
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
