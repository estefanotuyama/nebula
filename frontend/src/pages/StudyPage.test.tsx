import { render, screen } from "@testing-library/react"
import { MemoryRouter, Route, Routes } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { apiFetch } from "@/lib/api"
import StudyPage from "@/pages/StudyPage"

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api")
  return {
    ...actual,
    apiFetch: vi.fn(),
  }
})

vi.mock("@/hooks/useStudyStream", () => ({
  useStudyStream: () => ({
    progress: null,
    isComplete: false,
    error: null,
  }),
}))

describe("StudyPage", () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset()
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    })
  })

  it("shows an old-study fallback when ready content has no outline headings", async () => {
    vi.mocked(apiFetch).mockImplementation(async (path: string) => {
      if (path === "/studies/study-1") {
        return {
          id: "study-1",
          title: "Indexes",
          summary: "How indexes speed up lookup.",
          status: "ready",
          language: "en",
          source_filename: "indexes.pdf",
          source_file_url: "https://example.com/indexes.pdf",
          total_slides: 3,
          created_at: "2026-04-25T00:00:00Z",
          updated_at: "2026-04-25T00:00:00Z",
          generated_at: "2026-04-25T00:00:00Z",
          blocks: [
            {
              type: "text",
              id: "blk_01",
              content: "Indexes avoid scanning every row.",
              style: "default",
              source_slides: [1],
            },
          ],
        }
      }

      if (path === "/studies/study-1/path") {
        return []
      }

      throw new Error(`Unexpected path: ${path}`)
    })

    render(
      <MemoryRouter initialEntries={["/study/study-1"]}>
        <Routes>
          <Route path="/study/:id" element={<StudyPage />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(
      await screen.findByText("Outline unavailable for this study."),
    ).toBeInTheDocument()
  })
})
