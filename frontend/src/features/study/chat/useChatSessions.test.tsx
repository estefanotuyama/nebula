import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api")
  return {
    ...actual,
    listStudyChatSessions: vi.fn(),
    createStudyChatSession: vi.fn(),
    updateStudyChatSession: vi.fn(),
    deleteStudyChatSession: vi.fn(),
  }
})

import {
  createStudyChatSession,
  deleteStudyChatSession,
  listStudyChatSessions,
  updateStudyChatSession,
  type StudyChatSession,
} from "@/lib/api"
import { useChatSessions } from "@/features/study/chat/useChatSessions"

const mockListStudyChatSessions = vi.mocked(listStudyChatSessions)
const mockCreateStudyChatSession = vi.mocked(createStudyChatSession)
const mockUpdateStudyChatSession = vi.mocked(updateStudyChatSession)
const mockDeleteStudyChatSession = vi.mocked(deleteStudyChatSession)

let nextId = 1

function apiSession(overrides: Partial<StudyChatSession> = {}): StudyChatSession {
  const id = overrides.id ?? `chat-${nextId++}`
  return {
    id,
    study_id: "study-1",
    title: "Tutor",
    block_context: null,
    messages: [],
    created_at: "2026-05-05T00:00:00Z",
    updated_at: `2026-05-05T00:00:${String(nextId).padStart(2, "0")}Z`,
    ...overrides,
  }
}

beforeEach(() => {
  nextId = 1
  vi.clearAllMocks()
  mockListStudyChatSessions.mockResolvedValue([])
  mockCreateStudyChatSession.mockImplementation(async (_studyId, data) =>
    apiSession({
      title: data.block_context ? `About ${data.block_context.type}` : "Tutor",
      block_context: data.block_context ?? null,
      messages: data.messages ?? [],
    }),
  )
  mockUpdateStudyChatSession.mockImplementation(
    async (_studyId, sessionId, data) =>
      apiSession({
        id: sessionId,
        title: data.title ?? "Tutor",
        block_context: data.block_context ?? null,
        messages: data.messages ?? [],
      }),
  )
  mockDeleteStudyChatSession.mockResolvedValue(undefined)
})

describe("useChatSessions", () => {
  it("starts with no active or stacked sessions", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    await waitFor(() => expect(mockListStudyChatSessions).toHaveBeenCalled())
    expect(result.current.activeSession).toBeNull()
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("loads existing sessions as stacked chats", async () => {
    mockListStudyChatSessions.mockResolvedValue([
      apiSession({ id: "chat-saved", title: "Saved chat" }),
    ])

    const { result } = renderHook(() => useChatSessions("study-1"))

    await waitFor(() =>
      expect(result.current.stackedSessions[0]?.title).toBe("Saved chat"),
    )
    expect(result.current.activeSession).toBeNull()
  })

  it("opens a Tutor session from New chat", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())

    await waitFor(() => expect(result.current.activeSession?.title).toBe("Tutor"))
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("minimizes and restores sessions", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    await waitFor(() => expect(result.current.activeSession).not.toBeNull())
    const sessionId = result.current.activeSession!.id

    act(() => result.current.minimizeSession(sessionId))

    expect(result.current.activeSession).toBeNull()
    expect(result.current.stackedSessions).toHaveLength(1)

    act(() => result.current.restoreSession(sessionId))

    expect(result.current.activeSession?.id).toBe(sessionId)
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("creates and focuses contextual block sessions", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => {
      result.current.openBlockSession({ id: "block-1", type: "callout" })
    })

    await waitFor(() =>
      expect(result.current.activeSession?.title).toBe("About callout"),
    )
    const contextualId = result.current.activeSession?.id
    expect(result.current.stackedSessions).toHaveLength(0)

    act(() => result.current.minimizeSession(contextualId!))
    act(() => {
      result.current.openBlockSession({ id: "block-1", type: "callout" })
    })

    expect(result.current.activeSession?.id).toBe(contextualId)
    expect(result.current.stackedSessions).toHaveLength(0)
  })

  it("creates separate empty sessions for New chat", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    await waitFor(() => expect(result.current.activeSession).not.toBeNull())
    const firstSessionId = result.current.activeSession!.id
    act(() => result.current.startNewSession())
    await waitFor(() =>
      expect(result.current.activeSession?.id).not.toBe(firstSessionId),
    )

    expect(result.current.sessions).toHaveLength(2)
    expect(result.current.activeSession?.messages).toHaveLength(0)
    expect(result.current.stackedSessions).toHaveLength(1)
  })

  it("renames a session through the API", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    await waitFor(() => expect(result.current.activeSession?.serverId).not.toBeNull())
    const sessionId = result.current.activeSession!.id
    const serverId = result.current.activeSession!.serverId

    await act(async () => {
      await result.current.renameSession(sessionId, "Exam prep")
    })

    expect(mockUpdateStudyChatSession).toHaveBeenCalledWith("study-1", serverId, {
      title: "Exam prep",
    })
    expect(result.current.activeSession?.title).toBe("Exam prep")
  })

  it("deletes a session through the API", async () => {
    const { result } = renderHook(() => useChatSessions("study-1"))

    act(() => result.current.startNewSession())
    await waitFor(() => expect(result.current.activeSession?.serverId).not.toBeNull())
    const sessionId = result.current.activeSession!.id
    const serverId = result.current.activeSession!.serverId

    await act(async () => {
      await result.current.deleteSession(sessionId)
    })

    expect(mockDeleteStudyChatSession).toHaveBeenCalledWith("study-1", serverId)
    expect(result.current.activeSession).toBeNull()
    expect(result.current.sessions).toHaveLength(0)
  })
})
