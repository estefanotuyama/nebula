import { useEffect, useRef } from "react"
import { X } from "lucide-react"
import { Eyebrow } from "@/components/atmosphere"
import { ChatMessageBubble } from "./ChatMessage"
import { ChatInput } from "./ChatInput"
import { SuggestedQuestions } from "./SuggestedQuestions"
import { useChatStream } from "./useChatStream"
import { useResizablePanel } from "./useResizablePanel"

interface ChatPanelProps {
  studyId: string
  blockContext?: { id?: string; type: string } | null
  onClose: () => void
}

function formatBlockTopic(type: string) {
  return type.replace(/_/g, " ")
}

export function ChatPanel({ studyId, blockContext, onClose }: ChatPanelProps) {
  const { messages, isStreaming, error, sendMessage, resetChat } =
    useChatStream()
  const { panelRef, initialWidth, handlePointerDown } = useResizablePanel({
    storageKey: "nebula-chat-panel-width",
    minWidth: 320,
    maxWidth: 700,
    defaultWidth: 400,
  })
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = scrollRef.current
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }, [messages])

  useEffect(() => {
    resetChat()
  }, [blockContext?.id, resetChat])

  function handleSend(message: string) {
    sendMessage(studyId, message, blockContext?.id)
  }

  const isEmpty = messages.length === 0

  return (
    <>
      <div
        className="fixed inset-0 z-40"
        style={{ background: "rgba(0, 0, 0, 0.45)" }}
        onClick={onClose}
      />

      <div
        ref={panelRef}
        className="fixed right-0 top-0 z-50 flex h-dvh w-full flex-col bg-bg animate-in slide-in-from-right duration-200 md:w-auto"
        style={{
          width: window.innerWidth >= 768 ? initialWidth : undefined,
          borderLeft: "1px solid rgba(244, 245, 251, 0.08)",
        }}
      >
        <div
          onPointerDown={handlePointerDown}
          className="group absolute left-0 top-0 z-10 hidden h-full w-1.5 cursor-col-resize md:block"
        >
          <div className="absolute inset-y-0 left-0 w-0.5 bg-fg/40 opacity-0 transition-opacity group-hover:opacity-100" />
        </div>

        <div className="flex shrink-0 items-center justify-between px-6 pt-7 pb-3">
          <div className="flex flex-col gap-1">
            <Eyebrow>Tutor</Eyebrow>
            {blockContext && (
              <p>
                <Eyebrow as="span">About:</Eyebrow>{" "}
                <span
                  className="serif text-fg italic"
                  style={{ fontSize: 12.5 }}
                >
                  {formatBlockTopic(blockContext.type)}
                </span>
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
            aria-label="Close chat"
          >
            <X className="size-4" />
          </button>
        </div>

        <div
          ref={scrollRef}
          className="min-h-0 flex-1 overflow-y-auto px-6 py-4"
        >
          {isEmpty ? (
            <SuggestedQuestions
              blockType={blockContext?.type}
              onSelect={handleSend}
            />
          ) : (
            <div className="flex flex-col gap-4">
              {messages.map((msg, i) => (
                <ChatMessageBubble
                  key={i}
                  role={msg.role}
                  content={msg.content}
                  isStreaming={
                    isStreaming &&
                    i === messages.length - 1 &&
                    msg.role === "assistant"
                  }
                />
              ))}
            </div>
          )}

          {error && (
            <p
              className="mt-3 text-center text-warning"
              style={{ fontSize: 12 }}
            >
              {error}
            </p>
          )}
        </div>

        <div className="shrink-0">
          <ChatInput onSend={handleSend} isStreaming={isStreaming} />
        </div>
      </div>
    </>
  )
}
