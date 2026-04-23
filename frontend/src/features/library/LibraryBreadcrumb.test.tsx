import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LibraryBreadcrumb } from "./LibraryBreadcrumb"

describe("LibraryBreadcrumb", () => {
  const segments = [
    { id: null, name: "Library" },
    { id: "f1", name: "2026" },
    { id: "f2", name: "BD2" },
  ]

  it("renders ancestor segments with separators and current as title", () => {
    render(<LibraryBreadcrumb segments={segments} onNavigate={() => {}} />)

    expect(screen.getByText("Library")).toBeInTheDocument()
    expect(screen.getByText("2026")).toBeInTheDocument()
    expect(screen.getByText("BD2")).toBeInTheDocument()
    expect(screen.getAllByText("/")).toHaveLength(1)
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("BD2")
  })

  it("calls onNavigate when ancestor segment is clicked", async () => {
    const onNavigate = vi.fn()
    render(<LibraryBreadcrumb segments={segments} onNavigate={onNavigate} />)

    await userEvent.click(screen.getByText("Library"))
    expect(onNavigate).toHaveBeenCalledWith(null)

    await userEvent.click(screen.getByText("2026"))
    expect(onNavigate).toHaveBeenCalledWith("f1")
  })

  it("calls onNavigate via back arrow to parent", async () => {
    const onNavigate = vi.fn()
    render(<LibraryBreadcrumb segments={segments} onNavigate={onNavigate} />)

    await userEvent.click(screen.getByLabelText("Go back"))
    expect(onNavigate).toHaveBeenCalledWith("f1")
  })

  it("renders only title with no back arrow at root", () => {
    const rootSegments = [{ id: null, name: "Library" }]
    render(<LibraryBreadcrumb segments={rootSegments} onNavigate={() => {}} />)

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Library")
    expect(screen.queryByLabelText("Go back")).not.toBeInTheDocument()
    expect(screen.queryByText("/")).not.toBeInTheDocument()
  })
})
