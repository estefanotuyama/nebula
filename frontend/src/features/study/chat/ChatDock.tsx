import { useEffect, useRef } from "react"
import { ChevronRight, Plus, X } from "lucide-react"
import { Eyebrow, LumDivider } from "@/components/atmosphere"
import { ChatInput } from "@/features/study/chat/ChatInput"
import { ChatMessageBubble } from "@/features/study/chat/ChatMessage"
import { SuggestedQuestions } from "@/features/study/chat/SuggestedQuestions"
import type { ChatSession } from "@/features/study/chat/useChatSessions"
import { useResizablePanel } from "@/features/study/chat/useResizablePanel"

interface ChatDockProps {
  activeSession: ChatSession | null
  stackedSessions: ChatSession[]
  onNewChat: () => void
  onMinimize: (sessionId: string) => void
  onRestore: (sessionId: string) => void
  onClearContext: (sessionId: string) => void
  onSend: (sessionId: string, message: string) => void
  onCollapse: () => void
}

function formatBlockTopic(type: string) {
  return type.replace(/_/g, " ")
}

export function ChatDock({
  activeSession,
  stackedSessions,
  onNewChat,
  onMinimize,
  onRestore,
  onClearContext,
  onSend,
  onCollapse,
}: ChatDockProps) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const { panelRef, initialWidth, handlePointerDown } = useResizablePanel({
    storageKey: "nebula-chat-dock-width",
    minWidth: 320,
    maxWidth: 720,
    defaultWidth: 360,
  })

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [activeSession?.messages])

  function handleSend(message: string) {
    if (!activeSession) return
    onSend(activeSession.id, message)
  }

  const isEmpty = activeSession?.messages.length === 0
  const blockContext = activeSession?.blockContext ?? null

  return (
    <div
      ref={panelRef}
      style={{ width: initialWidth }}
      className="relative flex h-full min-h-0 flex-col overflow-hidden bg-bg"
    >
      <div
        onPointerDown={handlePointerDown}
        className="group absolute left-0 top-0 z-10 h-full w-1.5 cursor-col-resize"
      >
        <div className="absolute inset-y-0 left-0 w-0.5 bg-fg/40 opacity-0 transition-opacity group-hover:opacity-100" />
      </div>

      {!activeSession ? (
        <div className="relative flex h-full flex-col px-6 py-7">
          <div className="absolute left-0 top-[10%] bottom-[10%]">
            <LumDivider direction="v" strength="faint" />
          </div>

          <div className="mb-4 flex items-center justify-between gap-3">
            <Eyebrow>Tutor</Eyebrow>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={onNewChat}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-fg transition-colors hover:bg-white/10"
                style={{
                  fontSize: 12,
                  background:
                    "linear-gradient(145deg, rgba(255,255,255,0.09) 0%, rgba(255,255,255,0.04) 100%)",
                  backdropFilter: "blur(12px)",
                  WebkitBackdropFilter: "blur(12px)",
                  boxShadow:
                    "inset 0 1.5px 0 rgba(255,255,255,0.24), inset 0 0 0 1px rgba(255,255,255,0.10)",
                }}
              >
                <Plus className="size-3" />
                New chat
              </button>
              <button
                type="button"
                onClick={onCollapse}
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Hide chat"
              >
                <ChevronRight className="size-4" />
              </button>
            </div>
          </div>

          {stackedSessions.length > 0 ? (
            <div className="flex flex-col gap-2">
              {stackedSessions.map((session) => (
                <button
                  key={session.id}
                  type="button"
                  onClick={() => onRestore(session.id)}
                  className="rounded-md px-3 py-2.5 text-left transition-colors hover:bg-white/10"
                  style={{
                    background:
                      "linear-gradient(145deg, rgba(255,255,255,0.065) 0%, rgba(255,255,255,0.025) 100%)",
                    backdropFilter: "blur(16px) saturate(160%)",
                    WebkitBackdropFilter: "blur(16px) saturate(160%)",
                    boxShadow:
                      "inset 0 1.5px 0 rgba(255,255,255,0.20), inset 0 0 0 1px rgba(255,255,255,0.08)",
                  }}
                >
                  <p className="serif truncate text-fg" style={{ fontSize: 14 }}>
                    {session.title}
                  </p>
                  <p
                    className="mt-1 truncate text-fg-muted"
                    style={{ fontSize: 12 }}
                  >
                    {session.messages[0]?.content ??
                      (session.blockContext
                        ? `About ${formatBlockTopic(session.blockContext.type)}`
                        : "Empty chat")}
                  </p>
                </button>
              ))}
            </div>
          ) : (
            <div className="mt-12 flex flex-col gap-3">
              <p
                className="serif text-fg italic"
                style={{ fontSize: 16, lineHeight: 1.5 }}
              >
                Tutor is ready when you need it.
              </p>
              <p
                className="text-fg-muted"
                style={{ fontSize: 12.5, lineHeight: 1.55 }}
              >
                Start a new chat or ask from any block to open contextual help.
              </p>
            </div>
          )}
        </div>
      ) : (
        <div className="relative flex h-full min-h-0 flex-col">
          <div className="absolute left-0 top-[10%] bottom-[10%]">
            <LumDivider direction="v" strength="faint" />
          </div>

          <div className="flex shrink-0 items-center justify-between px-6 pt-7 pb-3">
            <Eyebrow>Tutor</Eyebrow>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={onNewChat}
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="New chat"
              >
                <Plus className="size-4" />
              </button>
              <button
                type="button"
                onClick={() => onMinimize(activeSession.id)}
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Minimize chat"
              >
                <X className="size-4" />
              </button>
              <button
                type="button"
                onClick={onCollapse}
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Hide chat"
              >
                <ChevronRight className="size-4" />
              </button>
            </div>
          </div>

          {blockContext && (
            <div className="flex shrink-0 items-center justify-between gap-3 px-6 pb-3">
              <p>
                <Eyebrow as="span">About:</Eyebrow>{" "}
                <span
                  className="serif text-fg italic"
                  style={{ fontSize: 12.5 }}
                >
                  {formatBlockTopic(blockContext.type)}
                </span>
              </p>
              <button
                type="button"
                onClick={() => onClearContext(activeSession.id)}
                className="text-fg-muted transition-colors hover:text-fg"
                style={{ fontSize: 11 }}
              >
                Clear
              </button>
            </div>
          )}

          <div className="flex min-h-0 flex-1 flex-col">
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
                  {activeSession.messages.map((msg, i) => (
                    <ChatMessageBubble
                      key={i}
                      role={msg.role}
                      content={msg.content}
                      isStreaming={
                        activeSession.isStreaming &&
                        i === activeSession.messages.length - 1 &&
                        msg.role === "assistant"
                      }
                    />
                  ))}
                </div>
              )}

              {activeSession.error && (
                <p
                  className="mt-3 text-center text-warning"
                  style={{ fontSize: 12 }}
                >
                  {activeSession.error}
                </p>
              )}
            </div>

            <div className="shrink-0">
              <ChatInput
                onSend={handleSend}
                isStreaming={activeSession.isStreaming}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
