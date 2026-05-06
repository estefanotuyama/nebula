import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import {
  BASE_URL,
  createStudyChatSession,
  deleteStudyChatSession,
  listStudyChatSessions,
  updateStudyChatSession,
  type StudyChatSession,
} from "@/lib/api"
import type { ChatMessage } from "@/features/study/chat/useChatStream"

export interface ChatBlockContext {
  id?: string
  type: string
}

export interface ChatSession {
  id: string
  serverId: string | null
  title: string
  blockContext: ChatBlockContext | null
  messages: ChatMessage[]
  isStreaming: boolean
  error: string | null
  updatedAt: number
  isMinimized: boolean
}

function createId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID()
  }
  return `chat-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function formatBlockType(type: string): string {
  return type.replace(/_/g, " ")
}

function defaultTitle(blockContext: ChatBlockContext | null): string {
  return blockContext ? `About ${formatBlockType(blockContext.type)}` : "Tutor"
}

function createLocalSession(
  blockContext: ChatBlockContext | null = null,
): ChatSession {
  return {
    id: createId(),
    serverId: null,
    title: defaultTitle(blockContext),
    blockContext,
    messages: [],
    isStreaming: false,
    error: null,
    updatedAt: Date.now(),
    isMinimized: false,
  }
}

function fromApiSession(
  session: StudyChatSession,
  isMinimized = true,
): ChatSession {
  return {
    id: session.id,
    serverId: session.id,
    title: session.title,
    blockContext: session.block_context,
    messages: session.messages,
    isStreaming: false,
    error: null,
    updatedAt: Date.parse(session.updated_at) || Date.now(),
    isMinimized,
  }
}

function titleFromMessage(message: string): string {
  return message.length > 42 ? `${message.slice(0, 39)}...` : message
}

function sameBlockContext(
  session: ChatSession,
  blockContext: ChatBlockContext,
): boolean {
  return Boolean(
    session.blockContext?.id &&
      blockContext.id &&
      session.blockContext.id === blockContext.id,
  )
}

export function useChatSessions(studyId: string) {
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null)
  const sessionsRef = useRef(sessions)
  const abortRefs = useRef(new Map<string, AbortController>())

  useEffect(() => {
    sessionsRef.current = sessions
  }, [sessions])

  useEffect(() => {
    abortRefs.current.forEach((controller) => controller.abort())
    abortRefs.current.clear()
    setSessions([])
    setActiveSessionId(null)

    if (!studyId) return

    let cancelled = false

    async function loadSessions() {
      try {
        const loaded = await listStudyChatSessions(studyId)
        if (cancelled) return
        setSessions((current) =>
          current.length > 0
            ? current
            : loaded.map((session) => fromApiSession(session)),
        )
      } catch {
        if (!cancelled) setSessions([])
      }
    }

    void loadSessions()

    return () => {
      cancelled = true
    }
  }, [studyId])

  const activeSession = useMemo(
    () => sessions.find((session) => session.id === activeSessionId) ?? null,
    [activeSessionId, sessions],
  )

  const stackedSessions = useMemo(
    () =>
      sessions
        .filter((session) => session.id !== activeSessionId)
        .sort((a, b) => b.updatedAt - a.updatedAt),
    [activeSessionId, sessions],
  )

  const setSessionError = useCallback((sessionId: string, error: string | null) => {
    setSessions((prev) =>
      prev.map((session) =>
        session.id === sessionId ? { ...session, error } : session,
      ),
    )
  }, [])

  const activateSession = useCallback((session: ChatSession) => {
    setSessions((prev) => [
      ...prev
        .filter((item) => item.id !== session.id)
        .map((item) => ({ ...item, isMinimized: true })),
      { ...session, isMinimized: false },
    ])
    setActiveSessionId(session.id)
  }, [])

  const createAndActivateSession = useCallback(
    async (blockContext: ChatBlockContext | null) => {
      if (!studyId) return

      const localSession = createLocalSession(blockContext)
      activateSession(localSession)

      try {
        const savedSession = await createStudyChatSession(studyId, {
          block_context: blockContext,
        })
        const currentSession = sessionsRef.current.find(
          (session) => session.id === localSession.id,
        )
        const title = currentSession?.title ?? savedSession.title
        const messages = currentSession?.messages ?? savedSession.messages

        setSessions((prev) =>
          prev.map((session) =>
            session.id === localSession.id
              ? {
                  ...session,
                  serverId: savedSession.id,
                  title,
                  updatedAt: Date.parse(savedSession.updated_at) || Date.now(),
                }
              : session,
          ),
        )
        if (title !== savedSession.title || messages.length > 0) {
          void updateStudyChatSession(studyId, savedSession.id, {
            title,
            messages,
          })
        }
      } catch {
        setSessionError(
          localSession.id,
          "Chat could not be saved yet. You can still use it in this tab.",
        )
      }
    },
    [activateSession, setSessionError, studyId],
  )

  const startNewSession = useCallback(() => {
    void createAndActivateSession(null)
  }, [createAndActivateSession])

  const minimizeSession = useCallback((sessionId: string) => {
    setSessions((prev) =>
      prev.map((session) =>
        session.id === sessionId
          ? { ...session, isMinimized: true, updatedAt: Date.now() }
          : session,
      ),
    )
    setActiveSessionId((current) => (current === sessionId ? null : current))
  }, [])

  const restoreSession = useCallback((sessionId: string) => {
    setSessions((prev) =>
      prev.map((session) =>
        session.id === sessionId
          ? { ...session, isMinimized: false, updatedAt: Date.now() }
          : { ...session, isMinimized: true },
      ),
    )
    setActiveSessionId(sessionId)
  }, [])

  const openBlockSession = useCallback(
    (blockContext: ChatBlockContext) => {
      const existing = sessionsRef.current.find((session) =>
        sameBlockContext(session, blockContext),
      )

      if (existing) {
        restoreSession(existing.id)
        return
      }

      void createAndActivateSession(blockContext)
    },
    [createAndActivateSession, restoreSession],
  )

  const renameSession = useCallback(
    (sessionId: string, title: string) => {
      if (!studyId) return
      const session = sessionsRef.current.find((item) => item.id === sessionId)
      if (!session) return

      const nextTitle = title.trim()
      setSessions((prev) =>
        prev.map((item) =>
          item.id === sessionId
            ? { ...item, title: nextTitle, updatedAt: Date.now() }
            : item,
        ),
      )

      if (!session.serverId) return

      void updateStudyChatSession(studyId, session.serverId, {
        title: nextTitle,
      }).catch(() => {
        setSessionError(sessionId, "Chat rename could not be saved.")
      })
    },
    [setSessionError, studyId],
  )

  const deleteSession = useCallback(
    async (sessionId: string) => {
      if (!studyId) return
      const session = sessionsRef.current.find((item) => item.id === sessionId)
      if (!session) return

      abortRefs.current.get(sessionId)?.abort()
      abortRefs.current.delete(sessionId)

      if (session.serverId) {
        await deleteStudyChatSession(studyId, session.serverId)
      }

      setSessions((prev) => prev.filter((s) => s.id !== sessionId))
      setActiveSessionId((current) => (current === sessionId ? null : current))
    },
    [studyId],
  )

  const clearBlockContext = useCallback(
    (sessionId: string) => {
      const session = sessionsRef.current.find((item) => item.id === sessionId)
      if (!session || !studyId) return

      setSessions((prev) =>
        prev.map((item) =>
          item.id === sessionId
            ? { ...item, blockContext: null, title: "Tutor" }
            : item,
        ),
      )
      if (session.serverId) {
        void updateStudyChatSession(studyId, session.serverId, {
          title: "Tutor",
          block_context: null,
        }).catch(() => {
          setSessionError(sessionId, "Could not clear context.")
        })
      }
    },
    [setSessionError, studyId],
  )

  const appendAssistantToken = useCallback((sessionId: string, text: string) => {
    setSessions((prev) =>
      prev.map((session) => {
        if (session.id !== sessionId) return session
        const messages = [...session.messages]
        const last = messages[messages.length - 1]
        if (last?.role === "assistant") {
          messages[messages.length - 1] = {
            ...last,
            content: last.content + text,
          }
        }
        return { ...session, messages, updatedAt: Date.now() }
      }),
    )
  }, [])

  const setSessionStreaming = useCallback(
    (sessionId: string, isStreaming: boolean) => {
      setSessions((prev) =>
        prev.map((session) =>
          session.id === sessionId ? { ...session, isStreaming } : session,
        ),
      )
    },
    [],
  )

  const streamMessage = useCallback(async function streamMessage(
    currentStudyId: string,
    sessionId: string,
    currentMessages: ChatMessage[],
    blockId: string | null,
    title: string,
  ) {
    const controller = new AbortController()
    abortRefs.current.set(sessionId, controller)

    const history = currentMessages.slice(0, -2)
    const message = currentMessages[currentMessages.length - 2]?.content ?? ""
    let assistantContent = ""

    try {
      const res = await fetch(`${BASE_URL}/studies/${currentStudyId}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history, block_id: blockId }),
        signal: controller.signal,
      })

      if (!res.ok) {
        const body = await res.text()
        throw new Error(body || `API error: ${res.status}`)
      }

      const reader = res.body?.getReader()
      if (!reader) throw new Error("No response body")

      const decoder = new TextDecoder()
      let buffer = ""

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })

        const lines = buffer.split("\n")
        buffer = lines.pop() ?? ""

        let currentEvent = ""
        for (const line of lines) {
          if (line.startsWith("event:")) {
            currentEvent = line.slice(6).trim()
          } else if (line.startsWith("data:") && currentEvent) {
            const data = line.slice(5).trim()
            if (!data) continue

            try {
              const parsed = JSON.parse(data)

              if (currentEvent === "token" && parsed.text) {
                assistantContent += parsed.text
                appendAssistantToken(sessionId, parsed.text)
              } else if (currentEvent === "error") {
                setSessionError(sessionId, parsed.message ?? "Chat error")
              }
            } catch {
              // Skip malformed stream chunks.
            }
            currentEvent = ""
          }
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setSessionError(
          sessionId,
          (err as Error).message ?? "Connection failed",
        )
      }
    } finally {
      const finalMessages = currentMessages.map((item, index) =>
        index === currentMessages.length - 1 && item.role === "assistant"
          ? { ...item, content: assistantContent }
          : item,
      )

      const latestSession = sessionsRef.current.find(
        (session) => session.id === sessionId,
      )

      if (!controller.signal.aborted && latestSession?.serverId) {
        void updateStudyChatSession(currentStudyId, latestSession.serverId, {
          title,
          messages: finalMessages,
        }).catch(() => {
          setSessionError(sessionId, "Messages could not be saved. Refresh may lose this conversation.")
        })
      }

      setSessionStreaming(sessionId, false)
      abortRefs.current.delete(sessionId)
    }
  }, [appendAssistantToken, setSessionError, setSessionStreaming])

  const sendMessage = useCallback(
    (sessionId: string, message: string) => {
      const session = sessionsRef.current.find((s) => s.id === sessionId)
      if (!session || session.isStreaming) return

      const userMessage: ChatMessage = { role: "user", content: message }
      const nextMessages: ChatMessage[] = [
        ...session.messages,
        userMessage,
        { role: "assistant", content: "" },
      ]
      const nextTitle =
        session.messages.length === 0 && !session.blockContext
          ? titleFromMessage(message)
          : session.title

      setSessions((prev) =>
        prev.map((item) =>
          item.id === sessionId
            ? {
                ...item,
                title: nextTitle,
                messages: nextMessages,
                error: null,
                isStreaming: true,
                updatedAt: Date.now(),
              }
            : item,
        ),
      )

      queueMicrotask(() => {
        void streamMessage(
          studyId,
          sessionId,
          nextMessages,
          session.blockContext?.id ?? null,
          nextTitle,
        )
      })
    },
    [streamMessage, studyId],
  )

  return {
    sessions,
    activeSession,
    stackedSessions,
    activeSessionId,
    startNewSession,
    minimizeSession,
    restoreSession,
    openBlockSession,
    renameSession,
    deleteSession,
    clearBlockContext,
    sendMessage,
  }
}
