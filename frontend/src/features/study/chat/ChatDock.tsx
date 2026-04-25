import { useEffect, useRef } from "react"
import { MessageCircle, Plus, Sparkles, X } from "lucide-react"
import { ChatInput } from "@/features/study/chat/ChatInput"
import { ChatMessageBubble } from "@/features/study/chat/ChatMessage"
import { SuggestedQuestions } from "@/features/study/chat/SuggestedQuestions"
import type { ChatSession } from "@/features/study/chat/useChatSessions"

interface ChatDockProps {
  activeSession: ChatSession | null
  minimizedSessions: ChatSession[]
  onNewChat: () => void
  onMinimize: (sessionId: string) => void
  onRestore: (sessionId: string) => void
  onClearContext: (sessionId: string) => void
  onSend: (sessionId: string, message: string) => void
}

export function ChatDock({
  activeSession,
  minimizedSessions,
  onNewChat,
  onMinimize,
  onRestore,
  onClearContext,
  onSend,
}: ChatDockProps) {
  const scrollRef = useRef<HTMLDivElement>(null)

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
    <div className="flex h-full flex-col bg-surface/40">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="size-3.5 text-nebula-primary" />
          <h3 className="font-heading text-[15px] font-medium tracking-tight text-foreground">
            Tutor
          </h3>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onNewChat}
            className="flex size-7 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-hover hover:text-foreground"
            aria-label="New chat"
          >
            <Plus className="size-4" />
          </button>
          {activeSession && (
            <button
              type="button"
              onClick={() => onMinimize(activeSession.id)}
              className="flex size-7 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-hover hover:text-foreground"
              aria-label="Minimize chat"
            >
              <X className="size-4" />
            </button>
          )}
        </div>
      </div>

      {activeSession && blockContext && (
        <div className="flex items-center justify-between gap-3 border-b border-border bg-nebula-primary/5 px-4 py-2.5">
          <p className="font-sans text-[10.5px] font-semibold uppercase tracking-[0.14em] text-nebula-primary">
            About this {blockContext.type.replace(/_/g, " ")}
          </p>
          <button
            type="button"
            onClick={() => onClearContext(activeSession.id)}
            className="text-[11px] text-text-muted transition-colors hover:text-foreground"
          >
            Clear
          </button>
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col">
        {activeSession ? (
          <>
            <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4">
              {isEmpty ? (
                <SuggestedQuestions
                  blockType={blockContext?.type}
                  onSelect={handleSend}
                />
              ) : (
                <div className="flex flex-col gap-3">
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
                <p className="mt-3 text-center text-xs text-nebula-rose">
                  {activeSession.error}
                </p>
              )}
            </div>

            <ChatInput
              onSend={handleSend}
              isStreaming={activeSession.isStreaming}
            />
          </>
        ) : (
          <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
            <MessageCircle className="mb-3 size-6 text-nebula-primary" />
            <p className="text-sm font-medium text-foreground">
              Tutor is minimized
            </p>
            <p className="mt-1 text-xs leading-relaxed text-text-muted">
              Restore a saved chat or start a new one when you need help.
            </p>
            <button
              type="button"
              onClick={onNewChat}
              className="mt-4 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/80"
            >
              New chat
            </button>
          </div>
        )}
      </div>

      {minimizedSessions.length > 0 && (
        <div className="border-t border-border px-3 py-3">
          <p className="mb-2 px-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-text-muted">
            Saved chats
          </p>
          <div className="flex flex-col gap-2">
            {minimizedSessions.map((session) => (
              <button
                key={session.id}
                type="button"
                onClick={() => onRestore(session.id)}
                className="rounded-lg border border-border bg-surface px-3 py-2 text-left transition-colors hover:bg-surface-hover"
              >
                <p className="truncate text-sm font-medium text-foreground">
                  {session.title}
                </p>
                <p className="mt-0.5 truncate text-xs text-text-muted">
                  {session.messages[0]?.content ??
                    (session.blockContext
                      ? `About ${session.blockContext.type.replace(/_/g, " ")}`
                      : "Empty chat")}
                </p>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
