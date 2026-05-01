import { render, screen } from "@testing-library/react"
import { MemoryRouter, Route, Routes } from "react-router"
import { describe, expect, it } from "vitest"

import AppLayout from "@/components/layout/AppLayout"

function renderAt(path: string) {
    render(
        <MemoryRouter initialEntries={[path]}>
            <Routes>
                <Route element={<AppLayout />}>
                    <Route path="/library" element={<div>Library page</div>} />
                    <Route path="/study/:id" element={<div>Study page</div>} />
                </Route>
            </Routes>
        </MemoryRouter>,
    )
}

describe("AppLayout", () => {
    it("renders the routed Outlet inside the cosmic shell", () => {
        renderAt("/library")
        expect(screen.getByText("Library page")).toBeInTheDocument()
    })

    it("renders study route content", () => {
        renderAt("/study/study-1")
        expect(screen.getByText("Study page")).toBeInTheDocument()
    })
})
