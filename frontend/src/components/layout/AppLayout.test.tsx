import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes } from "react-router"
import { describe, expect, it } from "vitest"

import AppLayout from "@/components/layout/AppLayout"

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/library" element={<div>Library page</div>} />
          <Route path="/settings" element={<div>Settings page</div>} />
          <Route path="/study/:id" element={<div>Study page</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe("AppLayout", () => {
  it("keeps the sidebar expanded outside study pages", () => {
    renderAt("/library")

    expect(screen.getByText("Nebula")).toBeInTheDocument()
    expect(screen.getByText("Library")).toBeInTheDocument()
    expect(screen.queryByLabelText("Expand sidebar")).not.toBeInTheDocument()
  })

  it("collapses the sidebar by default on study pages and can expand it", async () => {
    renderAt("/study/study-1")

    expect(screen.getByText("N")).toBeInTheDocument()
    expect(screen.queryByText("Library")).not.toBeInTheDocument()

    await userEvent.click(screen.getByLabelText("Expand sidebar"))

    expect(screen.getByText("Nebula")).toBeInTheDocument()
    expect(screen.getByText("Library")).toBeInTheDocument()
    expect(screen.getByLabelText("Collapse sidebar")).toBeInTheDocument()
  })
})
