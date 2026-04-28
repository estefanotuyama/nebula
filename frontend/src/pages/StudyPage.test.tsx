import { render, screen } from "@testing-library/react"
import { MemoryRouter, Route, Routes } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { apiFetch, type StudyDetail, type FolderPathItem } from "@/lib/api"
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

  function mockStudyPage({
    study,
    path = [],
  }: {
    study: StudyDetail
    path?: FolderPathItem[]
  }) {
    vi.mocked(apiFetch).mockImplementation(async (requestPath: string) => {
      if (requestPath === `/studies/${study.id}`) {
        return study
      }

      if (requestPath === `/studies/${study.id}/path`) {
        return path
      }

      throw new Error(`Unexpected path: ${requestPath}`)
    })

    render(
      <MemoryRouter initialEntries={[`/study/${study.id}`]}>
        <Routes>
          <Route path="/study/:id" element={<StudyPage />} />
        </Routes>
      </MemoryRouter>,
    )
  }

  const baseStudy: StudyDetail = {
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
    blocks: [],
  }

  it("shows an old-study fallback when ready content has no outline headings", async () => {
    mockStudyPage({
      study: {
        ...baseStudy,
        blocks: [
          {
            type: "text",
            id: "blk_01",
            content: "Indexes avoid scanning every row.",
            style: "default",
            source_slides: [1],
          },
        ],
      },
    })

    expect(
      await screen.findByText("Outline unavailable for this study."),
    ).toBeInTheDocument()
  })

  it("renders the outline pill and no persistent outline rail for ready studies with headings", async () => {
    mockStudyPage({
      study: {
        ...baseStudy,
        blocks: [
          {
            type: "heading",
            id: "intro",
            level: "1",
            text: "Introduction",
            source_slides: [1],
          },
          {
            type: "heading",
            id: "details",
            level: "2",
            text: "Round Robin",
            source_slides: [2],
          },
        ],
      },
    })

    expect(await screen.findByRole("button", { name: /§1 \/ 2/ })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Collapse outline" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Show outline" })).not.toBeInTheDocument()
    expect(screen.queryByText("Hide")).not.toBeInTheDocument()
  })

  it("renders the contextual top row with back label and metadata", async () => {
    mockStudyPage({
      study: baseStudy,
      path: [{ id: "folder-1", name: "Astro" }],
    })

    expect(await screen.findByRole("button", { name: "← Astro" })).toBeInTheDocument()
    expect(screen.getByText("3 slides")).toBeInTheDocument()
    expect(screen.getByText("Generated 25 Apr")).toBeInTheDocument()
  })
})
