import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LibraryBreadcrumb } from "./LibraryBreadcrumb"

describe("LibraryBreadcrumb", () => {
    const nestedSegments = [
        { id: null, name: "Library" },
        { id: "f1", name: "2026" },
        { id: "f2", name: "BD2" },
    ]

    it("shows previous and current segment names with a back affordance", () => {
        render(
            <LibraryBreadcrumb segments={nestedSegments} onNavigate={() => {}} />,
        )

        const back = screen.getByRole("button", { name: /back to 2026/i })
        expect(back).toHaveTextContent("2026")
        expect(back).toHaveTextContent("BD2")
    })

    it("calls onNavigate with the previous segment id when clicked", async () => {
        const onNavigate = vi.fn()
        render(
            <LibraryBreadcrumb
                segments={nestedSegments}
                onNavigate={onNavigate}
            />,
        )

        await userEvent.click(
            screen.getByRole("button", { name: /back to 2026/i }),
        )
        expect(onNavigate).toHaveBeenCalledWith("f1")
    })

    it("renders nothing at root", () => {
        const rootSegments = [{ id: null, name: "Library" }]
        const { container } = render(
            <LibraryBreadcrumb
                segments={rootSegments}
                onNavigate={() => {}}
            />,
        )
        expect(container.firstChild).toBeNull()
    })
})
