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

const SAMPLE_OUTLINE = {
  title: "TCP/IP Foundations",
  scope_summary: "Covers the layered model and packet flow.",
  core_insight: "Reliability is built on top of unreliable delivery.",
  prerequisites: ["basic networking vocabulary"],
  preamble_blocks: [
    { type: "text", brief: "Lead: frame why a layered model matters." },
  ],
  sections: [
    {
      heading: "Why a layered model",
      color: "violet",
      learning_goal: "Explain why TCP/IP is split into layers.",
      concepts: ["abstraction", "modularity"],
      blocks: [
        { type: "text", brief: "Motivate the layering with a concrete handoff scenario." },
        { type: "callout", brief: "Define 'abstraction layer' as it's used here." },
        { type: "key_points", brief: "Recap three reasons layering wins over a monolith." },
      ],
    },
  ],
  estimated_block_count: 18,
}

describe("LearnTopicPage", () => {
  let createStudyBody: { outline?: unknown } | null
  let planRequestBody: { feedback?: string | null } | null
  let chatResponseText: string

  beforeEach(() => {
    createStudyBody = null
    planRequestBody = null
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

        if (url.endsWith("/learn/plan")) {
          planRequestBody = JSON.parse(String(init?.body))
          return new Response(JSON.stringify(SAMPLE_OUTLINE), {
            status: 200,
            headers: { "Content-Type": "application/json" },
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

  it("renders the hero state with no assistant greeting bubble", () => {
    renderPage()

    expect(screen.getByText("What do you want to learn?")).toBeInTheDocument()
    expect(
      screen.queryByText("What would you like to learn about today?"),
    ).not.toBeInTheDocument()
    expect(
      screen.getByPlaceholderText("Describe a topic, a concept, or a syllabus…"),
    ).toBeInTheDocument()
    // Suggestion chips are present
    expect(
      screen.getByRole("button", { name: "Database normalization" }),
    ).toBeInTheDocument()
  })

  it("transitions from hero to chat when a user message is sent", async () => {
    chatResponseText = 'event: token\ndata: {"text":"What focus?"}\n\nevent: done\ndata: {}\n\n'

    renderPage()

    await userEvent.click(
      screen.getByRole("button", { name: "Database normalization" }),
    )

    await waitFor(() => {
      expect(
        screen.getByText("Database normalization"),
      ).toBeInTheDocument()
      expect(
        screen.getByPlaceholderText("Reply to refine the topic…"),
      ).toBeInTheDocument()
    })
  })

  it("requests a plan when intake signals ready, shows OutlinePreview, and creates study with outline", async () => {
    chatResponseText = [
      'event: token\ndata: {"text":"I have enough context."}\n\n',
      "event: ready\ndata: {}\n\n",
      'event: done\ndata: {"ready":true}\n\n',
    ].join("")

    renderPage()

    await userEvent.type(
      screen.getByPlaceholderText("Describe a topic, a concept, or a syllabus…"),
      "Teach me TCP/IP{Enter}",
    )

    // Outline appears
    await screen.findByText("TCP/IP Foundations")
    expect(planRequestBody).toMatchObject({
      transcript: [
        { role: "user", content: "Teach me TCP/IP" },
        { role: "assistant", content: "I have enough context." },
      ],
      language: "en",
    })

    await userEvent.click(
      screen.getByRole("button", { name: /Looks good/ }),
    )

    await screen.findByText("Study page")

    expect(createStudyBody).not.toBeNull()
    expect(createStudyBody).toMatchObject({
      language: "en",
      folder_id: "networks",
      outline: { title: "TCP/IP Foundations" },
    })
    expect(screen.getByTestId("folder-path")).toHaveTextContent(
      "Library / Networks",
    )
  })

  it("re-requests the plan with feedback when user clicks Tweak", async () => {
    chatResponseText = [
      'event: token\ndata: {"text":"Got it."}\n\n',
      "event: ready\ndata: {}\n\n",
      'event: done\ndata: {"ready":true}\n\n',
    ].join("")

    renderPage()

    await userEvent.type(
      screen.getByPlaceholderText("Describe a topic, a concept, or a syllabus…"),
      "Teach me TCP/IP{Enter}",
    )

    await screen.findByText("TCP/IP Foundations")

    await userEvent.click(
      screen.getByRole("button", { name: /Tweak the plan/ }),
    )

    const feedbackBox = await screen.findByPlaceholderText(/What should change/)
    await userEvent.type(feedbackBox, "Make it shorter")
    await userEvent.click(screen.getByRole("button", { name: "Replan" }))

    await waitFor(() => {
      expect(planRequestBody).toMatchObject({ feedback: "Make it shorter" })
    })
  })
})
