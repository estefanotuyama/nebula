import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it } from "vitest"

import { ChatDock } from "@/features/study/chat/ChatDock"
import type { ChatSession } from "@/features/study/chat/useChatSessions"

function createSession(id: string, title = "Tutor"): ChatSession {
  return {
    id,
    serverId: id,
    title,
    blockContext: null,
    messages: [],
    isStreaming: false,
    error: null,
    updatedAt: Date.now(),
    isMinimized: false,
  }
}

function Probe({ startsActive = true }: { startsActive?: boolean }) {
  const [sessions, setSessions] = useState<ChatSession[]>(
    startsActive ? [createSession("chat-1")] : [],
  )
  const [activeId, setActiveId] = useState<string | null>(
    startsActive ? "chat-1" : null,
  )
  const activeSession = sessions.find((session) => session.id === activeId) ?? null
  const stackedSessions = sessions.filter((session) => session.id !== activeId)

  return (
    <ChatDock
      activeSession={activeSession}
      stackedSessions={stackedSessions}
      onNewChat={() => {
        const next = createSession(`chat-${sessions.length + 1}`)
        setSessions((prev) => [...prev, next])
        setActiveId(next.id)
      }}
      onMinimize={(sessionId) => {
        setSessions((prev) =>
          prev.map((session) =>
            session.id === sessionId
              ? { ...session, isMinimized: true }
              : session,
          ),
        )
        setActiveId(null)
      }}
      onRestore={(sessionId) => {
        setSessions((prev) =>
          prev.map((session) =>
            session.id === sessionId
              ? { ...session, isMinimized: false }
              : session,
          ),
        )
        setActiveId(sessionId)
      }}
      onRename={(sessionId, title) => {
        setSessions((prev) =>
          prev.map((session) =>
            session.id === sessionId ? { ...session, title } : session,
          ),
        )
      }}
      onDelete={(sessionId) => {
        setSessions((prev) => prev.filter((session) => session.id !== sessionId))
        setActiveId((current) => (current === sessionId ? null : current))
      }}
      onClearContext={() => {}}
      onSend={() => {}}
      onCollapse={() => {}}
    />
  )
}

describe("ChatDock", () => {
  it("shows a top stack empty state when no chat is active", () => {
    render(<Probe startsActive={false} />)

    expect(screen.getByRole("button", { name: /New chat/i })).toBeInTheDocument()
    expect(screen.getByText("Tutor is ready when you need it.")).toBeInTheDocument()
    expect(screen.queryByText("Try asking")).not.toBeInTheDocument()
  })

  it("minimizes active chat into a top-aligned restorable card", async () => {
    render(<Probe />)

    expect(screen.getByText("Try asking")).toBeInTheDocument()

    await userEvent.click(screen.getByLabelText("Minimize chat"))

    expect(screen.queryByText("Try asking")).not.toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: /Tutor.*Empty chat/i }),
    ).toBeInTheDocument()

    await userEvent.click(
      screen.getByRole("button", { name: /Tutor.*Empty chat/i }),
    )

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })

  it("starts a new empty chat from stack mode", async () => {
    render(<Probe startsActive={false} />)

    await userEvent.click(screen.getByRole("button", { name: /New chat/i }))

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })

  it("renames an active chat from its options menu", async () => {
    render(<Probe />)

    await userEvent.click(screen.getByLabelText("Active chat options"))
    await userEvent.click(await screen.findByText("Rename"))

    const input = await screen.findByRole("textbox")
    await userEvent.clear(input)
    await userEvent.type(input, "Exam prep")
    await userEvent.click(screen.getByRole("button", { name: "Rename" }))

    expect(await screen.findByText("Exam prep")).toBeInTheDocument()
  })

  it("deletes an active chat from its options menu", async () => {
    render(<Probe />)

    await userEvent.click(screen.getByLabelText("Active chat options"))
    await userEvent.click(await screen.findByText("Delete"))
    expect(await screen.findByText("Delete chat")).toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: "Delete" }))

    expect(
      await screen.findByText("Tutor is ready when you need it."),
    ).toBeInTheDocument()
  })

  it("opens a stacked chat options menu without restoring the chat", async () => {
    render(<Probe />)

    await userEvent.click(screen.getByLabelText("Minimize chat"))
    await userEvent.click(screen.getByLabelText("Chat options: Tutor"))

    expect(await screen.findByText("Rename")).toBeInTheDocument()
    expect(screen.queryByText("Try asking")).not.toBeInTheDocument()
  })
})
