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

function Probe() {
  const [sessions, setSessions] = useState<ChatSession[]>([
    createSession("chat-1"),
  ])
  const [activeId, setActiveId] = useState("chat-1")
  const activeSession = sessions.find((session) => session.id === activeId) ?? null
  const minimizedSessions = sessions.filter((session) => session.isMinimized)

  return (
    <ChatDock
      activeSession={activeSession}
      minimizedSessions={minimizedSessions}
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
        setActiveId("")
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
  it("minimizes active chat into a restorable card", async () => {
    render(<Probe />)

    expect(screen.getByText("Try asking")).toBeInTheDocument()

    await userEvent.click(screen.getByLabelText("Minimize chat"))

    expect(screen.getByText("Tutor is minimized")).toBeInTheDocument()
    expect(screen.getByText("Saved chats")).toBeInTheDocument()

    await userEvent.click(screen.getByRole("button", { name: /Tutor/i }))

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })

  it("starts a new empty chat from the dock", async () => {
    render(<Probe />)

    await userEvent.click(screen.getByLabelText("New chat"))

    expect(screen.getByText("Try asking")).toBeInTheDocument()
  })
})
