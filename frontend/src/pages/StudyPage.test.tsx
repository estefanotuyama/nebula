import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { apiFetch, retryStudy, type StudyDetail, type FolderPathItem } from "@/lib/api"
import StudyPage from "@/pages/StudyPage"

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api")
  return {
    ...actual,
    apiFetch: vi.fn(),
    retryStudy: vi.fn(),
    listStudyChatSessions: vi.fn().mockResolvedValue([]),
    createStudyChatSession: vi.fn(),
    updateStudyChatSession: vi.fn(),
    deleteStudyChatSession: vi.fn(),
  }
})

vi.mock("@/hooks/useStudyStream", () => ({
  useStudyStream: () => ({
    progress: null,
    isComplete: false,
    error: null,
    reset: vi.fn(),
  }),
}))

describe("StudyPage", () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset()
    vi.mocked(retryStudy).mockReset()
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: true,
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

  it("renders the floating outline pill with the active section label for ready studies", async () => {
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

    expect(await screen.findByText("Introduction")).toBeInTheDocument()
    expect(screen.getByText(/§\d \/ 2/)).toBeInTheDocument()
  })

  it("renders the back affordance with the parent folder name and slide count", async () => {
    mockStudyPage({
      study: baseStudy,
      path: [{ id: "folder-1", name: "Astro" }],
    })

    expect(
      await screen.findByRole("button", { name: "Astro" }),
    ).toBeInTheDocument()
    expect(screen.getByText("3 slides")).toBeInTheDocument()
  })

  it("opens study rename and delete dialogs from the options menu", async () => {
    mockStudyPage({ study: baseStudy })

    await userEvent.click(await screen.findByLabelText("Study options"))
    await userEvent.click(await screen.findByText("Rename"))

    expect(await screen.findByRole("textbox")).toHaveValue("Indexes")

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }))
    await userEvent.click(screen.getByLabelText("Study options"))
    await userEvent.click(await screen.findByText("Delete"))

    expect(await screen.findByText("Delete study")).toBeInTheDocument()
    expect(screen.getByText(/This action cannot be undone/)).toBeInTheDocument()
  })

  it("collapses and restores the desktop Tutor sidebar", async () => {
    mockStudyPage({ study: baseStudy })

    await userEvent.click(await screen.findByLabelText("Hide chat"))

    // When tutor is collapsed, the chrome shows a "Tutor" reopen button.
    expect(await screen.findByLabelText("Show tutor")).toBeInTheDocument()

    await userEvent.click(screen.getByLabelText("Show tutor"))

    expect(await screen.findByLabelText("Hide chat")).toBeInTheDocument()
  })

  it("shows retry and start-over buttons when generation has failed", async () => {
    mockStudyPage({
      study: { ...baseStudy, status: "failed", blocks: null },
    })

    expect(
      await screen.findByRole("button", { name: "Retry generation" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Start over" }),
    ).toBeInTheDocument()
    expect(screen.getByText("Study generation failed")).toBeInTheDocument()
  })

  it("calls retry endpoint and clears the failed-state UI on retry click", async () => {
    const failedStudy: StudyDetail = {
      ...baseStudy,
      status: "failed",
      blocks: null,
    }
    const processingStudy: StudyDetail = { ...failedStudy, status: "processing" }

    let studyFetchCount = 0
    vi.mocked(apiFetch).mockImplementation(async (path: string) => {
      if (path === `/studies/${failedStudy.id}`) {
        studyFetchCount += 1
        // First fetch: failed (initial load). Refetch after retry: processing.
        return studyFetchCount === 1 ? failedStudy : processingStudy
      }
      if (path === `/studies/${failedStudy.id}/path`) {
        return []
      }
      throw new Error(`Unexpected path: ${path}`)
    })
    vi.mocked(retryStudy).mockResolvedValue({
      study_id: failedStudy.id,
      status: "processing",
    })

    render(
      <MemoryRouter initialEntries={[`/study/${failedStudy.id}`]}>
        <Routes>
          <Route path="/study/:id" element={<StudyPage />} />
        </Routes>
      </MemoryRouter>,
    )

    const retryButton = await screen.findByRole("button", { name: "Retry generation" })
    await userEvent.click(retryButton)

    expect(vi.mocked(retryStudy)).toHaveBeenCalledWith(failedStudy.id)

    // Once the study refetches as processing, the failed-state buttons disappear.
    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: "Retry generation" }),
      ).not.toBeInTheDocument()
    })
  })
})
