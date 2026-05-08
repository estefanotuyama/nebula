import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ArrowLeft, Loader2, Sparkles } from "lucide-react"
import { useLocation, useNavigate, useSearchParams } from "react-router"

import { Button } from "@/components/ui/button"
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

  // When the intake chat signals READY, automatically request a plan.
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

  const headerLanguagePicker = (
    <div className="flex gap-1.5">
      {STUDY_LANGUAGES.map((lang) => (
        <button
          key={lang.value}
          type="button"
          onClick={() => setLanguage(lang.value)}
          className={cn(
            "rounded-lg px-3 py-1.5 text-sm transition-colors",
            language === lang.value
              ? "bg-primary text-primary-foreground"
              : "bg-surface text-fg-secondary hover:bg-surface-2",
          )}
        >
          {lang.label}
        </button>
      ))}
    </div>
  )

  if (isHero) {
    return (
      <div className="relative mx-auto flex h-dvh w-full max-w-[52rem] flex-col px-6 py-6 md:px-8">
        <header className="flex shrink-0 items-start justify-between gap-4">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="-ml-2 text-fg-muted hover:text-fg"
            onClick={handleBack}
          >
            <ArrowLeft className="size-4" />
            Back
          </Button>
          {headerLanguagePicker}
        </header>

        <main className="flex flex-1 flex-col items-center justify-center pb-[10vh]">
          <div className="w-full max-w-[40rem] space-y-7">
            <div className="flex items-center justify-center gap-3 text-fg">
              <Sparkles className="size-5 text-fg-muted" />
              <h1 className="serif text-3xl font-semibold tracking-tight md:text-4xl">
                What do you want to learn?
              </h1>
            </div>

            <div className="overflow-hidden rounded-2xl border border-edge bg-bg-elev shadow-[0_30px_80px_-40px_rgba(0,0,0,0.5)]">
              <ChatInput
                onSend={handleSendMessage}
                isStreaming={isStreaming}
                placeholder="Describe a topic, a concept, or a syllabus…"
              />
            </div>

            <div className="flex flex-wrap justify-center gap-1.5">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => handleSendMessage(suggestion)}
                  disabled={isStreaming}
                  className="rounded-full border border-edge-faint bg-surface/60 px-3 py-1.5 text-xs text-fg-secondary transition-colors hover:border-edge hover:text-fg disabled:opacity-50"
                >
                  {suggestion}
                </button>
              ))}
            </div>

            {error && (
              <p className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-sm text-warning">
                {error}
              </p>
            )}
          </div>
        </main>
      </div>
    )
  }

  // Chat / planning / outline-confirm layout
  const showOutline = outline !== null
  const errorBanner = submitError ?? planError ?? error
  const inputDisabled =
    isStreaming || isSubmitting || isPlanning || showOutline

  let inputPlaceholder = "Reply to refine the topic…"
  if (isSubmitting) inputPlaceholder = "Creating your study…"
  else if (isPlanning) inputPlaceholder = "Designing your study plan…"
  else if (showOutline) inputPlaceholder = "Review your plan above"

  return (
    <div className="mx-auto flex h-dvh w-full max-w-[52rem] flex-col px-6 py-6 md:px-8">
      <header className="flex shrink-0 flex-col gap-4 border-b border-edge-faint pb-4 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="-ml-2 mb-2 text-fg-muted hover:text-fg"
            onClick={handleBack}
          >
            <ArrowLeft className="size-4" />
            Back
          </Button>
          <h1 className="text-2xl font-semibold text-fg">Learn Anything</h1>
        </div>

        {headerLanguagePicker}
      </header>

      <main className="flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto py-6">
          <div className="space-y-5">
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
              <div className="flex items-center gap-2 rounded-lg border border-edge-faint bg-bg-elev/40 px-4 py-3 text-sm text-fg-secondary">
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
          <p className="mb-3 rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-sm text-warning">
            {errorBanner}
          </p>
        )}

        <div className="shrink-0 overflow-hidden rounded-xl border border-edge bg-bg-elev">
          <ChatInput
            onSend={handleSendMessage}
            isStreaming={inputDisabled}
            placeholder={inputPlaceholder}
          />
        </div>

        {!showOutline && (
          <div className="mt-4 flex shrink-0 justify-end">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                if (!hasUserMessage || isStreaming || isPlanning) return
                planRequestedRef.current = true
                void requestPlan(transcript, language)
              }}
              disabled={!hasUserMessage || isStreaming || isPlanning}
              className="text-fg-secondary hover:text-fg"
            >
              {isPlanning && <Loader2 className="size-3.5 animate-spin" />}
              {isPlanning ? "Designing plan…" : "I'm ready — design plan"}
            </Button>
          </div>
        )}
      </main>
    </div>
  )
}
