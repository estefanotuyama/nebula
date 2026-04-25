import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { BASE_URL } from "@/lib/api"
import type { ChatMessage } from "@/features/study/chat/useChatStream"

export interface ChatBlockContext {
  id?: string
  type: string
}

export interface ChatSession {
  id: string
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

function createSession(blockContext: ChatBlockContext | null = null): ChatSession {
  return {
    id: createId(),
    title: blockContext ? `About ${formatBlockType(blockContext.type)}` : "Tutor",
    blockContext,
    messages: [],
    isStreaming: false,
    error: null,
    updatedAt: Date.now(),
    isMinimized: false,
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
  const [sessions, setSessions] = useState<ChatSession[]>(() => [
    createSession(),
  ])
  const [activeSessionId, setActiveSessionId] = useState<string | null>(
    () => sessions[0]?.id ?? null,
  )
  const sessionsRef = useRef(sessions)
  const abortRefs = useRef(new Map<string, AbortController>())

  useEffect(() => {
    sessionsRef.current = sessions
  }, [sessions])

  useEffect(() => {
    const initialSession = createSession()
    abortRefs.current.forEach((controller) => controller.abort())
    abortRefs.current.clear()
    setSessions([initialSession])
    setActiveSessionId(initialSession.id)
  }, [studyId])

  const activeSession = useMemo(
    () => sessions.find((session) => session.id === activeSessionId) ?? null,
    [activeSessionId, sessions],
  )

  const minimizedSessions = useMemo(
    () =>
      sessions
        .filter((session) => session.isMinimized)
        .sort((a, b) => b.updatedAt - a.updatedAt),
    [sessions],
  )

  const startNewSession = useCallback(() => {
    const session = createSession()
    setSessions((prev) => [
      ...prev.map((item) => ({ ...item, isMinimized: true })),
      session,
    ])
    setActiveSessionId(session.id)
  }, [])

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

  const openBlockSession = useCallback((blockContext: ChatBlockContext) => {
    const existing = sessionsRef.current.find((session) =>
      sameBlockContext(session, blockContext),
    )

    if (existing) {
      restoreSession(existing.id)
      return
    }

    const session = createSession(blockContext)
    setSessions((prev) => [
      ...prev.map((item) => ({ ...item, isMinimized: true })),
      session,
    ])
    setActiveSessionId(session.id)
  }, [restoreSession])

  const clearBlockContext = useCallback((sessionId: string) => {
    setSessions((prev) =>
      prev.map((session) =>
        session.id === sessionId
          ? { ...session, blockContext: null, title: "Tutor" }
          : session,
      ),
    )
  }, [])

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

  const setSessionError = useCallback((sessionId: string, error: string | null) => {
    setSessions((prev) =>
      prev.map((session) =>
        session.id === sessionId ? { ...session, error } : session,
      ),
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
  ) {
    const controller = new AbortController()
    abortRefs.current.set(sessionId, controller)

    const history = currentMessages.slice(0, -2)
    const message = currentMessages[currentMessages.length - 2]?.content ?? ""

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

      setSessions((prev) =>
        prev.map((item) =>
          item.id === sessionId
            ? {
                ...item,
                title:
                  item.messages.length === 0 && !item.blockContext
                    ? titleFromMessage(message)
                    : item.title,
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
        )
      })
    },
    [streamMessage, studyId],
  )

  return {
    sessions,
    activeSession,
    minimizedSessions,
    activeSessionId,
    startNewSession,
    minimizeSession,
    restoreSession,
    openBlockSession,
    clearBlockContext,
    sendMessage,
  }
}
