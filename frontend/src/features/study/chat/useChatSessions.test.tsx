import { act, renderHook } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { useChatSessions } from "@/features/study/chat/useChatSessions"

describe("useChatSessions", () => {
  it("starts with no active or stacked sessions", () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    expect(result.current.activeSession).toBeNull()
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("opens a Tutor session from New chat", () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())

    expect(result.current.activeSession?.title).toBe("Tutor")
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("minimizes and restores sessions", () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    const sessionId = result.current.activeSession!.id

    act(() => result.current.minimizeSession(sessionId))

    expect(result.current.activeSession).toBeNull()
    expect(result.current.stackedSessions).toHaveLength(1)

    act(() => result.current.restoreSession(sessionId))

    expect(result.current.activeSession?.id).toBe(sessionId)
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("creates and focuses contextual block sessions", () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => {
      result.current.openBlockSession({ id: "block-1", type: "callout" })
    })

    const contextualId = result.current.activeSession?.id
    expect(result.current.activeSession?.title).toBe("About callout")
    expect(result.current.stackedSessions).toHaveLength(0)

    act(() => result.current.minimizeSession(contextualId!))
    act(() => {
      result.current.openBlockSession({ id: "block-1", type: "callout" })
    })

    expect(result.current.activeSession?.id).toBe(contextualId)
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("creates separate empty sessions for New chat", () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    const firstSessionId = result.current.activeSession!.id
    act(() => result.current.startNewSession())

    expect(result.current.sessions).toHaveLength(2)
    expect(result.current.activeSession?.id).not.toBe(firstSessionId)
    expect(result.current.activeSession?.messages).toHaveLength(0)
    expect(result.current.stackedSessions).toHaveLength(1)
  })
})
