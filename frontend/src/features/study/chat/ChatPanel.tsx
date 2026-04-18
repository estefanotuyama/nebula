import { useEffect, useRef } from "react"
import { X } from "lucide-react"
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

export function ChatPanel({ studyId, blockContext, onClose }: ChatPanelProps) {
  const { messages, isStreaming, error, sendMessage, resetChat } =
    useChatStream()
  const { panelRef, initialWidth, handlePointerDown } = useResizablePanel({
    minWidth: 320,
    maxWidth: 700,
    defaultWidth: 400,
  })
  const scrollRef = useRef<HTMLDivElement>(null)

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    const el = scrollRef.current
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  }, [messages])

  // Reset chat when block context changes
  useEffect(() => {
    resetChat()
  }, [blockContext?.id, resetChat])

  function handleSend(message: string) {
    sendMessage(studyId, message, blockContext?.id)
  }

  const isEmpty = messages.length === 0

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/30"
        onClick={onClose}
      />

      {/* Panel */}
      <div
        ref={panelRef}
        className="fixed right-0 top-0 z-50 flex h-dvh w-full flex-col border-l border-border bg-background animate-in slide-in-from-right duration-200 md:w-auto"
        style={{ width: window.innerWidth >= 768 ? initialWidth : undefined }}
      >
        {/* Drag handle */}
        <div
          onPointerDown={handlePointerDown}
          className="group absolute left-0 top-0 z-10 hidden h-full w-1.5 cursor-col-resize md:block"
        >
          <div className="absolute inset-y-0 left-0 w-0.5 bg-primary/40 opacity-0 transition-opacity group-hover:opacity-100" />
        </div>

        {/* Header */}
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-foreground">
              Ask AI
            </h3>
            {blockContext && (
              <p className="text-xs text-text-muted">
                About this {blockContext.type.replace("_", " ")} block
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            className="flex size-7 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-hover hover:text-foreground"
          >
            <X className="size-4" />
          </button>
        </div>

        {/* Messages */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4">
          {isEmpty ? (
            <SuggestedQuestions
              blockType={blockContext?.type}
              onSelect={handleSend}
            />
          ) : (
            <div className="flex flex-col gap-3">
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
            <p className="mt-3 text-center text-xs text-nebula-rose">
              {error}
            </p>
          )}
        </div>

        {/* Input */}
        <ChatInput onSend={handleSend} isStreaming={isStreaming} />
      </div>
    </>
  )
}
