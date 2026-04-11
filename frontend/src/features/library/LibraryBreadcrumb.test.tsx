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

  it("renders all segment names with separators", () => {
    render(<LibraryBreadcrumb segments={segments} onNavigate={() => {}} />)

    expect(screen.getByText("Library")).toBeInTheDocument()
    expect(screen.getByText("2026")).toBeInTheDocument()
    expect(screen.getByText("BD2")).toBeInTheDocument()
    expect(screen.getAllByText("/")).toHaveLength(2)
  })

  it("calls onNavigate with segment id when non-last segment is clicked", async () => {
    const onNavigate = vi.fn()
    render(<LibraryBreadcrumb segments={segments} onNavigate={onNavigate} />)

    await userEvent.click(screen.getByText("Library"))
    expect(onNavigate).toHaveBeenCalledWith(null)

    await userEvent.click(screen.getByText("2026"))
    expect(onNavigate).toHaveBeenCalledWith("f1")
  })

  it("does not call onNavigate when last segment is clicked", async () => {
    const onNavigate = vi.fn()
    render(<LibraryBreadcrumb segments={segments} onNavigate={onNavigate} />)

    await userEvent.click(screen.getByText("BD2"))
    expect(onNavigate).not.toHaveBeenCalled()
  })
})
