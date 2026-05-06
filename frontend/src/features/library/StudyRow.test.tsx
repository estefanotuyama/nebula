import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { StudyRow } from "./StudyRow"

const defaultProps = {
    id: "study-1",
    title: "Database Normalization",
    summary: "Three normal forms and their application",
    totalSlides: 30,
    language: "en",
    createdAt: new Date(
        Date.now() - 1000 * 60 * 60 * 24 * 3,
    ).toISOString(),
    onClick: vi.fn(),
    onRename: vi.fn(),
    onDelete: vi.fn(),
}

beforeEach(() => {
    vi.clearAllMocks()
})

describe("StudyRow", () => {
    it("renders title, summary, language and slide count", () => {
        render(<StudyRow {...defaultProps} />)

        expect(
            screen.getByText("Database Normalization"),
        ).toBeInTheDocument()
        expect(
            screen.getByText("Three normal forms and their application"),
        ).toBeInTheDocument()
        expect(screen.getByText("EN")).toBeInTheDocument()
        expect(screen.getByText("30 slides")).toBeInTheDocument()
    })

    it("renders 'Untitled' when title is null", () => {
        render(<StudyRow {...defaultProps} title={null} />)

        expect(screen.getByText("Untitled")).toBeInTheDocument()
    })

    it("calls onClick when the row is clicked", async () => {
        render(<StudyRow {...defaultProps} />)

        await userEvent.click(screen.getByText("Database Normalization"))
        expect(defaultProps.onClick).toHaveBeenCalledOnce()
    })

    it("opens dropdown with Rename and Delete items on ellipsis click", async () => {
        render(<StudyRow {...defaultProps} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Study options" }),
        )

        await waitFor(() => {
            expect(screen.getByText("Rename")).toBeInTheDocument()
            expect(screen.getByText("Delete")).toBeInTheDocument()
        })
    })

    it("calls onRename with id and title when Rename is clicked", async () => {
        render(<StudyRow {...defaultProps} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Study options" }),
        )
        await userEvent.click(await screen.findByText("Rename"))

        await waitFor(() =>
            expect(defaultProps.onRename).toHaveBeenCalledWith(
                "study-1",
                "Database Normalization",
            ),
        )
        expect(defaultProps.onClick).not.toHaveBeenCalled()
    })

    it("calls onDelete with id and title when Delete is clicked", async () => {
        render(<StudyRow {...defaultProps} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Study options" }),
        )
        await userEvent.click(await screen.findByText("Delete"))

        await waitFor(() =>
            expect(defaultProps.onDelete).toHaveBeenCalledWith(
                "study-1",
                "Database Normalization",
            ),
        )
        expect(defaultProps.onClick).not.toHaveBeenCalled()
    })

    it("does not call onClick when the dropdown trigger is clicked", async () => {
        render(<StudyRow {...defaultProps} />)

        await userEvent.click(
            screen.getByRole("button", { name: "Study options" }),
        )

        expect(defaultProps.onClick).not.toHaveBeenCalled()
    })

    it("renders progress percentage when progress is provided", () => {
        render(<StudyRow {...defaultProps} progress={0.42} />)

        expect(screen.getByText("42%")).toBeInTheDocument()
    })

    it("renders 'done' when progress is 100%", () => {
        render(<StudyRow {...defaultProps} progress={1} />)

        expect(screen.getByText("done")).toBeInTheDocument()
    })
})
