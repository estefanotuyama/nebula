import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ArrowLeft, Loader2, Sparkles } from "lucide-react"
import { useLocation, useNavigate, useSearchParams } from "react-router"

import { Sidebar } from "@/components/Sidebar"
import { sidebarWidth, useSidebarMode } from "@/components/sidebar-mode"
import { GlassPill } from "@/components/atmosphere"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { ChatInput } from "@/features/study/chat/ChatInput"
import { ChatMessageBubble } from "@/features/study/chat/ChatMessage"
import { OutlinePreview } from "@/features/learn/OutlinePreview"
import {
  useIntakeChatStream,
  type IntakeChatMessage,
} from "@/features/learn/useIntakeChatStream"
import { useStudyPlanner } from "@/features/learn/useStudyPlanner"
import type { StudyOutline } from "@/features/learn/useStudyPlanner"
import { apiFetch } from "@/lib/api"
import {
  DEFAULT_STUDY_LANGUAGE,
  STUDY_LANGUAGES,
} from "@/lib/study-languages"
import { cn } from "@/lib/utils"

const SUGGESTIONS = [
  "Database normalization",
  "Recursion in Python",
  "TCP/IP fundamentals",
  "Linear algebra basics",
  "Krebs cycle",
] as const

function formatSubmitError(error: unknown) {
  if (!(error instanceof Error)) return "Failed to create study"
  if (error.message === "Load failed" || error.message === "Failed to fetch") {
    return "Could not reach the backend. Make sure the API is running and migrations are applied."
  }
  return error.message
}

interface StudyCreateResponse {
  study_id: string
  status: string
}

export default function LearnTopicPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const folderId = searchParams.get("folder_id")
  const folderPath = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath
  const [sidebarMode] = useSidebarMode()

  const [language, setLanguage] = useState(DEFAULT_STUDY_LANGUAGE)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const planRequestedRef = useRef(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  const { messages, isStreaming, error, readyToGenerate, sendMessage } =
    useIntakeChatStream()
  const {
    outline,
    isPlanning,
    planError,
    requestPlan,
    reset: resetPlan,
  } = useStudyPlanner()

  const hasUserMessage = messages.some((message) => message.role === "user")
  const isHero = messages.length === 0
  const transcript = useMemo<IntakeChatMessage[]>(
    () => messages.filter((m) => m.content.trim()),
    [messages],
  )

  useEffect(() => {
    if (!isHero) {
      scrollRef.current?.scrollIntoView?.({ block: "end" })
    }
  }, [messages, isHero, isPlanning, outline])

  function handleBack() {
    if (folderPath) {
      navigate("/library", { state: { folderPath } })
      return
    }
    navigate("/library")
  }

  const handleSendMessage = useCallback(
    (message: string) => {
      sendMessage(message, language)
      planRequestedRef.current = false
      resetPlan()
      setSubmitError(null)
    },
    [language, resetPlan, sendMessage],
  )

  useEffect(() => {
    if (
      !readyToGenerate ||
      isStreaming ||
      isPlanning ||
      outline ||
      planRequestedRef.current ||
      transcript.length === 0
    ) {
      return
    }
    planRequestedRef.current = true
    void requestPlan(transcript, language)
  }, [
    isPlanning,
    isStreaming,
    language,
    outline,
    readyToGenerate,
    requestPlan,
    transcript,
  ])

  const handleConfirmOutline = useCallback(
    async (confirmedOutline: StudyOutline) => {
      if (isSubmitting || isStreaming) return

      setIsSubmitting(true)
      setSubmitError(null)

      try {
        const data = await apiFetch<StudyCreateResponse>(
          "/studies/from-topic",
          {
            method: "POST",
            body: JSON.stringify({
              transcript,
              language,
              folder_id: folderId,
              outline: confirmedOutline,
            }),
          },
        )
        navigate(`/study/${data.study_id}`, {
          replace: true,
          state: { folderPath },
        })
      } catch (err) {
        setSubmitError(formatSubmitError(err))
        setIsSubmitting(false)
      }
    },
    [folderId, folderPath, isStreaming, isSubmitting, language, navigate, transcript],
  )

  const handleTweakOutline = useCallback(
    (feedback: string) => {
      if (transcript.length === 0) return
      void requestPlan(transcript, language, feedback)
    },
    [language, requestPlan, transcript],
  )

  const languagePicker = (
    <div className="flex gap-1.5">
      {STUDY_LANGUAGES.map((lang) => (
        <GlassPill
          key={lang.value}
          active={language === lang.value}
          as="button"
          onClick={() => setLanguage(lang.value)}
          style={{ padding: "6px 12px", borderRadius: 8, fontSize: 13 }}
        >
          {lang.label}
        </GlassPill>
      ))}
    </div>
  )

  const backButton = (
    <button
      type="button"
      onClick={handleBack}
      className="inline-flex items-center gap-1.5 text-fg-muted hover:text-fg"
      style={{ fontSize: 12.5 }}
    >
      <ArrowLeft className="size-3" strokeWidth={2} />
      Back
    </button>
  )

  // ── HERO ──────────────────────────────────────────────────────
  if (isHero) {
    return (
      <div
        className="grid h-dvh w-full [grid-template-columns:1fr] md:[grid-template-columns:var(--sidebar-w)_1fr]"
        style={{
          ["--sidebar-w" as string]: `${sidebarWidth(sidebarMode)}px`,
          transition:
            "grid-template-columns 280ms cubic-bezier(0.32, 0.72, 0, 1)",
        }}
      >
        <Sidebar active="library" />
        <div className="mx-auto flex h-full min-h-0 w-full max-w-[40rem] flex-col overflow-hidden px-8 pt-16 pb-6 md:py-6">
          <header className="flex shrink-0 items-center justify-between">
            {backButton}
            {languagePicker}
          </header>

          <main className="flex flex-1 flex-col items-center justify-center pb-[8vh]">
            <div className="w-full max-w-[35rem]">
              <div className="mb-7 flex items-center justify-center gap-3 text-fg">
                <Sparkles
                  className="size-5 text-fg-muted"
                  strokeWidth={1.5}
                />
                <h1
                  className="text-fg"
                  style={{
                    margin: 0,
                    fontSize: 28,
                    fontWeight: 500,
                    letterSpacing: "-0.015em",
                  }}
                >
                  What do you want to learn?
                </h1>
              </div>

              <div
                className="overflow-hidden"
                style={{
                  borderRadius: 18,
                  background:
                    "linear-gradient(145deg,rgba(255,255,255,0.07),rgba(255,255,255,0.02))",
                  backdropFilter: "blur(24px) saturate(180%)",
                  WebkitBackdropFilter: "blur(24px) saturate(180%)",
                  boxShadow:
                    "inset 0 1.5px 0 rgba(255,255,255,0.18), inset 0 0 0 1px rgba(255,255,255,0.08), 0 30px 80px -40px rgba(0,0,0,0.5)",
                }}
              >
                <ChatInput
                  onSend={handleSendMessage}
                  isStreaming={isStreaming}
                  placeholder="Describe a topic, a concept, or a syllabus…"
                />
              </div>

              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((suggestion) => (
                  <GlassPill
                    key={suggestion}
                    as="button"
                    onClick={() => handleSendMessage(suggestion)}
                    style={{
                      padding: "7px 14px",
                      fontSize: 12,
                      opacity: isStreaming ? 0.5 : 1,
                      pointerEvents: isStreaming ? "none" : undefined,
                    }}
                  >
                    {suggestion}
                  </GlassPill>
                ))}
              </div>

              {error && (
                <p
                  className="mt-5 rounded-lg px-3 py-2 text-sm text-warning"
                  style={{
                    background: "var(--warning-soft)",
                    boxShadow: "inset 0 0 0 1px var(--warning)",
                  }}
                >
                  {error}
                </p>
              )}
            </div>
          </main>
        </div>
      </div>
    )
  }

  // ── CONVERSATION ──────────────────────────────────────────────
  const showOutline = outline !== null
  const errorBanner = submitError ?? planError ?? error
  const inputDisabled =
    isStreaming || isSubmitting || isPlanning || showOutline

  let inputPlaceholder = "Reply to refine the topic…"
  if (isSubmitting) inputPlaceholder = "Creating your study…"
  else if (isPlanning) inputPlaceholder = "Designing your study plan…"
  else if (showOutline) inputPlaceholder = "Review your plan above"

  return (
    <div
      className="grid h-dvh w-full [grid-template-columns:1fr] md:[grid-template-columns:var(--sidebar-w)_1fr]"
      style={{
        ["--sidebar-w" as string]: `${sidebarWidth(sidebarMode)}px`,
        transition: "grid-template-columns 280ms cubic-bezier(0.32, 0.72, 0, 1)",
      }}
    >
      <Sidebar active="library" />
      <div className="mx-auto flex h-full w-full max-w-[40rem] flex-col px-8 py-6">
        <header className="flex shrink-0 items-center justify-between">
          {backButton}
          {languagePicker}
        </header>

        <main className="mt-5 flex min-h-0 flex-1 flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto pb-4">
            <div className="space-y-4">
              {messages.map((message, index) => (
                <ChatMessageBubble
                  key={`${message.role}-${index}`}
                  role={message.role}
                  content={message.content}
                  isStreaming={
                    isStreaming &&
                    index === messages.length - 1 &&
                    message.role === "assistant"
                  }
                />
              ))}

              {isPlanning && !showOutline && (
                <div
                  className="flex items-center gap-2 rounded-lg px-4 py-3 text-fg-secondary"
                  style={{
                    fontSize: 13,
                    background: "rgba(255,255,255,0.03)",
                    boxShadow:
                      "inset 0 0 0 1px rgba(255,255,255,0.05)",
                  }}
                >
                  <Loader2 className="size-4 animate-spin" />
                  Designing your study plan…
                </div>
              )}

              {showOutline && outline && (
                <OutlinePreview
                  outline={outline}
                  isPlanning={isPlanning}
                  isSubmitting={isSubmitting}
                  onConfirm={() => void handleConfirmOutline(outline)}
                  onTweak={handleTweakOutline}
                />
              )}

              <div ref={scrollRef} />
            </div>
          </div>

          {errorBanner && (
            <p
              className="mb-3 rounded-lg px-3 py-2 text-sm text-warning"
              style={{
                background: "var(--warning-soft)",
                boxShadow: "inset 0 0 0 1px var(--warning)",
              }}
            >
              {errorBanner}
            </p>
          )}

          <div
            className={cn(
              "shrink-0 overflow-hidden",
              inputDisabled && "opacity-70",
            )}
            style={{
              borderRadius: 14,
              background:
                "linear-gradient(145deg,rgba(255,255,255,0.05),rgba(255,255,255,0.02))",
              backdropFilter: "blur(16px)",
              WebkitBackdropFilter: "blur(16px)",
              boxShadow:
                "inset 0 1px 0 rgba(255,255,255,0.12), inset 0 0 0 1px rgba(255,255,255,0.07)",
            }}
          >
            <ChatInput
              onSend={handleSendMessage}
              isStreaming={inputDisabled}
              placeholder={inputPlaceholder}
            />
          </div>

          {!showOutline && (
            <div className="mt-3 flex shrink-0 justify-end">
              <button
                type="button"
                onClick={() => {
                  if (!hasUserMessage || isStreaming || isPlanning) return
                  planRequestedRef.current = true
                  void requestPlan(transcript, language)
                }}
                disabled={!hasUserMessage || isStreaming || isPlanning}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-fg-secondary transition-colors hover:text-fg disabled:opacity-50"
                style={{ fontSize: 12.5 }}
              >
                {isPlanning && <Loader2 className="size-3.5 animate-spin" />}
                {isPlanning ? "Designing plan…" : "I'm ready — design plan"}
              </button>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
