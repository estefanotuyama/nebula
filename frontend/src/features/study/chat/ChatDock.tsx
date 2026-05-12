import { useEffect, useRef, useState } from "react"
import { ChevronRight, Ellipsis, Pencil, Plus, Trash2, X } from "lucide-react"
import { Eyebrow, LumDivider } from "@/components/atmosphere"
import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { DeleteChatDialog } from "@/features/study/chat/DeleteChatDialog"
import { ChatInput } from "@/features/study/chat/ChatInput"
import { ChatMessageBubble } from "@/features/study/chat/ChatMessage"
import { RenameChatDialog } from "@/features/study/chat/RenameChatDialog"
import { SuggestedQuestions } from "@/features/study/chat/SuggestedQuestions"
import type { ChatSession } from "@/features/study/chat/useChatSessions"
import { useResizablePanel } from "@/features/study/chat/useResizablePanel"
import { formatRelativeTime } from "@/lib/format-time"

interface ChatDockProps {
  activeSession: ChatSession | null
  stackedSessions: ChatSession[]
  onNewChat: () => void
  onMinimize: (sessionId: string) => void
  onRestore: (sessionId: string) => void
  onRename: (sessionId: string, title: string) => Promise<void> | void
  onDelete: (sessionId: string) => Promise<void> | void
  onClearContext: (sessionId: string) => void
  onSend: (sessionId: string, message: string) => void
  onCollapse: () => void
}

const FIXED_PAST_CHATS_WIDTH = 320

function ChatSessionMenu({
  session,
  label,
  onRename,
  onDelete,
}: {
  session: ChatSession
  label: string
  onRename: (session: ChatSession) => void
  onDelete: (session: ChatSession) => void
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg data-[popup-open]:bg-fg/10 data-[popup-open]:text-fg"
        aria-label={label}
      >
        <Ellipsis className="size-4" />
      </DropdownMenuTrigger>
      <DropdownMenuPopup>
        <DropdownMenuItem onClick={() => onRename(session)}>
          <Pencil className="mr-2 inline size-3.5" />
          Rename
        </DropdownMenuItem>
        <DropdownMenuItem variant="destructive" onClick={() => onDelete(session)}>
          <Trash2 className="mr-2 inline size-3.5" />
          Delete
        </DropdownMenuItem>
      </DropdownMenuPopup>
    </DropdownMenu>
  )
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
  onRename,
  onDelete,
  onClearContext,
  onSend,
  onCollapse,
}: ChatDockProps) {
  const [renamingSession, setRenamingSession] = useState<ChatSession | null>(null)
  const [deletingSession, setDeletingSession] = useState<ChatSession | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const {
    panelRef,
    width: resizableWidth,
    handlePointerDown,
  } = useResizablePanel({
    storageKey: "nebula-chat-dock-width",
    minWidth: 300,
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
  const isActive = activeSession !== null
  // Past-chats view stays at a fixed width; only an open session is resizable.
  const width = isActive ? resizableWidth : FIXED_PAST_CHATS_WIDTH

  return (
    <div
      ref={panelRef}
      style={{ width }}
      className="relative flex h-full min-h-0 flex-col overflow-hidden"
    >
      {/* Left luminous edge — mirrors the sidebar's right edge so the panel
          feels like part of the page chrome rather than an overlay. */}
      <div className="pointer-events-none absolute left-0 top-[10%] bottom-[10%]">
        <LumDivider direction="v" strength="faint" />
      </div>

      {/* Resize handle: only present when a chat is actually open. */}
      {isActive && (
        <div
          onPointerDown={handlePointerDown}
          className="group absolute left-0 top-0 z-20 h-full w-2 cursor-col-resize"
          aria-hidden
        >
          <div
            className="absolute left-[3px] top-[10%] bottom-[10%] w-px opacity-0 transition-opacity duration-300 group-hover:opacity-100"
            style={{
              background:
                "linear-gradient(180deg, transparent, rgba(255,255,255,0.32) 50%, transparent)",
            }}
          />
        </div>
      )}

      {!activeSession ? (
        // ── Empty / past-chats stack ─────────────────────────────────────
        <div className="relative z-10 flex h-full min-h-0 flex-col">
          <div className="flex shrink-0 items-center justify-between gap-3 px-5 pt-3.5 pb-3">
            <Eyebrow>Tutor</Eyebrow>
            <div className="flex items-center">
              <button
                type="button"
                onClick={onNewChat}
                title="New chat"
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="New chat"
              >
                <Plus className="size-3.5" strokeWidth={1.75} />
              </button>
              <button
                type="button"
                onClick={onCollapse}
                title="Hide chat"
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Hide chat"
              >
                <ChevronRight className="size-3.5" strokeWidth={1.75} />
              </button>
            </div>
          </div>

          <div className="shrink-0 px-5 pb-3">
            <p
              className="serif italic text-fg-secondary"
              style={{ fontSize: 14, lineHeight: 1.5, margin: 0 }}
            >
              Tutor is ready when you need it.
            </p>
            <p
              className="mt-1 text-fg-muted"
              style={{ fontSize: 12, lineHeight: 1.5, margin: "4px 0 0" }}
            >
              Start a new chat or ask from any block.
            </p>
          </div>

          {stackedSessions.length > 0 ? (
            <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-5 pb-4 pt-1">
              {stackedSessions.map((session) => {
                const preview =
                  session.messages.findLast?.((m) => m.role === "assistant")
                    ?.content ??
                  session.messages[0]?.content ??
                  (session.blockContext
                    ? `About ${formatBlockTopic(session.blockContext.type)}`
                    : "Empty chat")
                return (
                  <div
                    key={session.id}
                    className="group relative rounded-[10px] transition-shadow"
                    style={{
                      background:
                        "linear-gradient(145deg, rgba(255,255,255,0.05), rgba(255,255,255,0.012))",
                      boxShadow:
                        "inset 0 1px 0 rgba(255,255,255,0.10), inset 0 0 0 1px rgba(255,255,255,0.05)",
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => onRestore(session.id)}
                      className="block w-full cursor-pointer rounded-[10px] px-3.5 pt-2.5 pb-2 text-left"
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <p
                          className="serif min-w-0 flex-1 truncate text-fg"
                          style={{
                            fontSize: 13.5,
                            fontWeight: 500,
                            letterSpacing: "-0.01em",
                          }}
                        >
                          {session.title}
                        </p>
                        <span
                          className="mono shrink-0 text-fg-faint"
                          style={{
                            fontSize: 9.5,
                            letterSpacing: "0.06em",
                          }}
                        >
                          {formatRelativeTime(session.updatedAt)}
                        </span>
                      </div>
                      <p
                        className="mt-0.5 text-fg-muted"
                        style={{
                          fontSize: 12,
                          lineHeight: 1.45,
                          display: "-webkit-box",
                          WebkitLineClamp: 2,
                          WebkitBoxOrient: "vertical",
                          overflow: "hidden",
                        }}
                      >
                        {preview}
                      </p>
                      <div
                        className="mono mt-1 text-fg-faint"
                        style={{ fontSize: 9.5, letterSpacing: "0.06em" }}
                      >
                        {session.messages.length}{" "}
                        {session.messages.length === 1 ? "message" : "messages"}
                      </div>
                    </button>
                    <div className="absolute bottom-1.5 right-1.5 opacity-0 transition-opacity group-hover:opacity-100">
                      <ChatSessionMenu
                        session={session}
                        label={`Chat options: ${session.title}`}
                        onRename={setRenamingSession}
                        onDelete={setDeletingSession}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="flex-1" />
          )}
        </div>
      ) : (
        // ── Active session ─────────────────────────────────────────────
        <div className="relative z-10 flex h-full min-h-0 flex-col">
          <div className="flex shrink-0 items-start justify-between gap-3 px-5 pt-3.5 pb-2">
            <div className="min-w-0">
              <Eyebrow>Tutor</Eyebrow>
              <p
                className="serif mt-1 truncate text-fg"
                style={{ fontSize: 14, fontWeight: 500, margin: "4px 0 0" }}
              >
                {activeSession.title}
              </p>
            </div>
            <div className="flex items-center">
              <button
                type="button"
                onClick={onNewChat}
                title="New chat"
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="New chat"
              >
                <Plus className="size-3.5" strokeWidth={1.75} />
              </button>
              <ChatSessionMenu
                session={activeSession}
                label="Active chat options"
                onRename={setRenamingSession}
                onDelete={setDeletingSession}
              />
              <button
                type="button"
                onClick={() => onMinimize(activeSession.id)}
                title="Minimize chat"
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Minimize chat"
              >
                <X className="size-3.5" strokeWidth={1.75} />
              </button>
              <button
                type="button"
                onClick={onCollapse}
                title="Hide chat"
                className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                aria-label="Hide chat"
              >
                <ChevronRight className="size-3.5" strokeWidth={1.75} />
              </button>
            </div>
          </div>

          {blockContext && (
            <div className="flex shrink-0 items-center justify-between gap-3 px-5 pb-2.5">
              <p
                className="italic text-fg-muted"
                style={{ fontSize: 11.5, margin: 0 }}
              >
                About:{" "}
                <span className="not-italic text-fg-secondary">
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
              className="min-h-0 flex-1 overflow-y-auto px-5 py-2"
            >
              {isEmpty ? (
                <SuggestedQuestions
                  blockType={blockContext?.type}
                  onSelect={handleSend}
                />
              ) : (
                <div className="flex flex-col gap-3.5">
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

            <div className="shrink-0 px-5 pt-3 pb-3.5">
              <div
                style={{
                  borderRadius: 12,
                  background:
                    "linear-gradient(145deg,rgba(255,255,255,0.06),rgba(255,255,255,0.02))",
                  boxShadow:
                    "inset 0 1px 0 rgba(255,255,255,0.14), inset 0 0 0 1px rgba(255,255,255,0.06)",
                  overflow: "hidden",
                }}
              >
                <ChatInput
                  onSend={handleSend}
                  isStreaming={activeSession.isStreaming}
                />
              </div>
            </div>
          </div>
        </div>
      )}
      <RenameChatDialog
        session={
          renamingSession
            ? { id: renamingSession.id, title: renamingSession.title }
            : null
        }
        onOpenChange={(open) => {
          if (!open) setRenamingSession(null)
        }}
        onRenamed={onRename}
      />
      <DeleteChatDialog
        session={
          deletingSession
            ? { id: deletingSession.id, title: deletingSession.title }
            : null
        }
        onOpenChange={(open) => {
          if (!open) setDeletingSession(null)
        }}
        onDeleted={onDelete}
      />
    </div>
  )
}
