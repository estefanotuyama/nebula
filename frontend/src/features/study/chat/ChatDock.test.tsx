import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it } from "vitest"

import { ChatDock } from "@/features/study/chat/ChatDock"
import type { ChatSession } from "@/features/study/chat/useChatSessions"

function createSession(id: string, title = "Tutor"): ChatSession {
  return {
    id,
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
      onClearContext={() => {}}
      onSend={() => {}}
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
    expect(screen.getByRole("button", { name: /Tutor/i })).toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: /Tutor/i }))

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })

  it("starts a new empty chat from stack mode", async () => {
    render(<Probe startsActive={false} />)

    await userEvent.click(screen.getByRole("button", { name: /New chat/i }))

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })
})
