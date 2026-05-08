import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { describe, expect, it } from "vitest"

import { NewStudyDialog } from "@/components/new-study-dialog"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"

const folderPath: BreadcrumbSegment[] = [
  { id: null, name: "Library" },
  { id: "folder-1", name: "Networks" },
]

function DialogHarness() {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        New study
      </button>
      <NewStudyDialog
        open={open}
        onOpenChange={setOpen}
        folderId="folder-1"
        folderPath={folderPath}
      />
    </>
  )
}

function LocationProbe() {
  const location = useLocation()
  const statePath = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath
  return (
    <div>
      <p data-testid="pathname">{location.pathname}</p>
      <p data-testid="search">{location.search}</p>
      <p data-testid="folder-path">
        {statePath?.map((segment) => segment.name).join(" / ") ?? "none"}
      </p>
    </div>
  )
}

function renderOpenDialog() {
  render(
    <MemoryRouter initialEntries={["/library"]}>
      <Routes>
        <Route
          path="/library"
          element={
            <NewStudyDialog
              open
              onOpenChange={() => {}}
              folderId="folder-1"
              folderPath={folderPath}
            />
          }
        />
        <Route path="/upload" element={<LocationProbe />} />
        <Route path="/learn" element={<LocationProbe />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("NewStudyDialog", () => {
  it("opens and shows both study creation modes", async () => {
    render(
      <MemoryRouter>
        <DialogHarness />
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole("button", { name: "New study" }))

    expect(screen.getByRole("heading", { name: "New study" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /From slides/i })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /Learn anything/i })).toBeInTheDocument()
  })

  it("routes the slide option with the current folder id and state", async () => {
    renderOpenDialog()

    await userEvent.click(screen.getByRole("link", { name: /From slides/i }))

    expect(screen.getByTestId("pathname")).toHaveTextContent("/upload")
    expect(screen.getByTestId("search")).toHaveTextContent("?folder_id=folder-1")
    expect(screen.getByTestId("folder-path")).toHaveTextContent(
      "Library / Networks",
    )
  })

  it("routes the learn option with the current folder id and state", async () => {
    renderOpenDialog()

    await userEvent.click(screen.getByRole("link", { name: /Learn anything/i }))

    expect(screen.getByTestId("pathname")).toHaveTextContent("/learn")
    expect(screen.getByTestId("search")).toHaveTextContent("?folder_id=folder-1")
    expect(screen.getByTestId("folder-path")).toHaveTextContent(
      "Library / Networks",
    )
  })
})
