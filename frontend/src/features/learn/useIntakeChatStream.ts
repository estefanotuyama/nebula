import { useCallback, useRef, useState } from "react"

import { BASE_URL } from "@/lib/api"

export interface IntakeChatMessage {
  role: "user" | "assistant"
  content: string
}

interface UseIntakeChatStreamReturn {
  messages: IntakeChatMessage[]
  isStreaming: boolean
  error: string | null
  readyToGenerate: boolean
  sendMessage: (message: string, language: string) => void
  resetChat: () => void
}

export function useIntakeChatStream(): UseIntakeChatStreamReturn {
  const [messages, setMessages] = useState<IntakeChatMessage[]>([])
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [readyToGenerate, setReadyToGenerate] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const streamingRef = useRef(false)
  const messagesRef = useRef<IntakeChatMessage[]>([])

  const sendMessage = useCallback((message: string, language: string) => {
    if (streamingRef.current) return
    streamingRef.current = true

    setError(null)
    setReadyToGenerate(false)
    setIsStreaming(true)

    const userMessage: IntakeChatMessage = { role: "user", content: message }

    setMessages((prev) => {
      const withUser = [...prev, userMessage]
      messagesRef.current = withUser
      return [...withUser, { role: "assistant", content: "" }]
    })

    queueMicrotask(() => {
      void doStream(messagesRef.current, language)
    })
  }, [])

  async function doStream(currentMessages: IntakeChatMessage[], language: string) {
    const controller = new AbortController()
    abortRef.current = controller

    const history = currentMessages.slice(0, -1)
    const message = currentMessages[currentMessages.length - 1].content

    try {
      const res = await fetch(`${BASE_URL}/learn/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history, language }),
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
              } else if (currentEvent === "ready") {
                setReadyToGenerate(true)
              } else if (currentEvent === "done" && parsed.ready) {
                setReadyToGenerate(true)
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
    setReadyToGenerate(false)
    setIsStreaming(false)
    streamingRef.current = false
  }, [])

  return {
    messages,
    isStreaming,
    error,
    readyToGenerate,
    sendMessage,
    resetChat,
  }
}
