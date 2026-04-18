import { useCallback, useRef, useState } from "react"

import { BASE_URL } from "@/lib/api"

export interface ChatMessage {
  role: "user" | "assistant"
  content: string
}

interface UseChatStreamReturn {
  messages: ChatMessage[]
  isStreaming: boolean
  error: string | null
  sendMessage: (
    studyId: string,
    message: string,
    blockId?: string | null,
  ) => void
  resetChat: () => void
}

export function useChatStream(): UseChatStreamReturn {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const streamingRef = useRef(false)
  const messagesRef = useRef<ChatMessage[]>([])

  const sendMessage = useCallback(
    (studyId: string, message: string, blockId?: string | null) => {
      if (streamingRef.current) return
      streamingRef.current = true

      setError(null)
      setIsStreaming(true)

      const userMessage: ChatMessage = { role: "user", content: message }

      setMessages((prev) => {
        const withUser = [...prev, userMessage]
        messagesRef.current = withUser
        return [...withUser, { role: "assistant", content: "" }]
      })

      // doStream is called outside setState to avoid React Strict Mode
      // running it twice (state updaters are called twice in dev mode)
      queueMicrotask(() => {
        doStream(studyId, messagesRef.current, blockId ?? null)
      })
    },
    [],
  )

  async function doStream(
    studyId: string,
    currentMessages: ChatMessage[],
    blockId: string | null,
  ) {
    const controller = new AbortController()
    abortRef.current = controller

    const history = currentMessages.slice(0, -1)
    const message = currentMessages[currentMessages.length - 1].content

    try {
      const res = await fetch(`${BASE_URL}/studies/${studyId}/chat`, {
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
                setMessages((prev) => {
                  const updated = [...prev]
                  const last = updated[updated.length - 1]
                  if (last.role === "assistant") {
                    updated[updated.length - 1] = {
                      ...last,
                      content: last.content + parsed.text,
                    }
                  }
                  return updated
                })
              } else if (currentEvent === "error") {
                setError(parsed.message ?? "Chat error")
              }
            } catch {
              // skip malformed JSON
            }
            currentEvent = ""
          }
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError((err as Error).message ?? "Connection failed")
      }
    } finally {
      setIsStreaming(false)
      streamingRef.current = false
      abortRef.current = null
    }
  }

  const resetChat = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort()
    }
    setMessages([])
    setError(null)
    setIsStreaming(false)
    streamingRef.current = false
  }, [])

  return { messages, isStreaming, error, sendMessage, resetChat }
}
