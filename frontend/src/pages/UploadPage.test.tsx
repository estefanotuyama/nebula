import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { describe, expect, it } from "vitest"

import UploadPage from "@/pages/UploadPage"

function LibraryProbe() {
  const location = useLocation()
  const folderPath = (
    location.state as { folderPath?: { id: string | null; name: string }[] } | null
  )?.folderPath

  return (
    <div>
      <p>Library page</p>
      <p data-testid="folder-path">
        {folderPath?.map((segment) => segment.name).join(" / ") ?? "none"}
      </p>
    </div>
  )
}

describe("UploadPage", () => {
  it("returns to the originating library folder when canceling", async () => {
    render(
      <MemoryRouter
        initialEntries={[
          {
            pathname: "/upload",
            search: "?folder_id=astro",
            state: {
              folderPath: [
                { id: null, name: "Library" },
                { id: "astro", name: "Astro" },
              ],
            },
          },
        ]}
      >
        <Routes>
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/library" element={<LibraryProbe />} />
        </Routes>
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))

    expect(screen.getByText("Library page")).toBeInTheDocument()
    expect(screen.getByTestId("folder-path")).toHaveTextContent("Library / Astro")
  })
})
