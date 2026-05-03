import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import LearnTopicPage from "@/pages/LearnTopicPage"

function StudyProbe() {
  const location = useLocation()
  const folderPath = (
    location.state as { folderPath?: { id: string | null; name: string }[] } | null
  )?.folderPath

  return (
    <div>
      <p>Study page</p>
      <p data-testid="folder-path">
        {folderPath?.map((segment) => segment.name).join(" / ") ?? "none"}
      </p>
    </div>
  )
}

function renderPage() {
  render(
    <MemoryRouter
      initialEntries={[
        {
          pathname: "/learn",
          search: "?folder_id=networks",
          state: {
            folderPath: [
              { id: null, name: "Library" },
              { id: "networks", name: "Networks" },
            ],
          },
        },
      ]}
    >
      <Routes>
        <Route path="/learn" element={<LearnTopicPage />} />
        <Route path="/study/:id" element={<StudyProbe />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("LearnTopicPage", () => {
  let createStudyBody: unknown
  let chatResponseText: string

  beforeEach(() => {
    createStudyBody = null
    chatResponseText = "event: done\ndata: {}\n\n"
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)

        if (url.endsWith("/learn/chat")) {
          return new Response(chatResponseText, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          })
        }

        if (url.endsWith("/studies/from-topic")) {
          createStudyBody = JSON.parse(String(init?.body))
          return new Response(
            JSON.stringify({ study_id: "study-123", status: "processing" }),
            {
              status: 201,
              headers: { "Content-Type": "application/json" },
            },
          )
        }

        return new Response("Not found", { status: 404 })
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("renders the initial assistant greeting and disables generation", () => {
    renderPage()

    expect(
      screen.getByText("What would you like to learn about today?"),
    ).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Generate now" })).toBeDisabled()
  })

  it("posts the transcript and navigates when generating a study", async () => {
    renderPage()

    await userEvent.type(
      screen.getByPlaceholderText("Describe what you want to learn..."),
      "I want to learn TCP/IP{Enter}",
    )

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate now" })).toBeEnabled()
    })

    await userEvent.click(screen.getByRole("button", { name: "Generate now" }))

    await screen.findByText("Study page")

    expect(createStudyBody).toEqual({
      transcript: [{ role: "user", content: "I want to learn TCP/IP" }],
      language: "en",
      folder_id: "networks",
    })
    expect(screen.getByTestId("folder-path")).toHaveTextContent(
      "Library / Networks",
    )
  })

  it("automatically creates the study when intake marks the transcript ready", async () => {
    chatResponseText = [
      'event: token\ndata: {"text":"I have enough context."}\n\n',
      "event: ready\ndata: {}\n\n",
      'event: done\ndata: {"ready":true}\n\n',
    ].join("")

    renderPage()

    await userEvent.type(
      screen.getByPlaceholderText("Describe what you want to learn..."),
      "I want to learn every topic on my networking exam{Enter}",
    )

    await screen.findByText("Study page")

    expect(createStudyBody).toEqual({
      transcript: [
        {
          role: "user",
          content: "I want to learn every topic on my networking exam",
        },
        { role: "assistant", content: "I have enough context." },
      ],
      language: "en",
      folder_id: "networks",
    })
  })
})
