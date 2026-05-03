import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ArrowLeft, Loader2 } from "lucide-react"
import { useLocation, useNavigate, useSearchParams } from "react-router"

import { Button } from "@/components/ui/button"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { ChatInput } from "@/features/study/chat/ChatInput"
import { ChatMessageBubble } from "@/features/study/chat/ChatMessage"
import {
  useIntakeChatStream,
  type IntakeChatMessage,
} from "@/features/learn/useIntakeChatStream"
import { apiFetch } from "@/lib/api"
import { cn } from "@/lib/utils"

const GREETING: IntakeChatMessage = {
  role: "assistant",
  content: "What would you like to learn about today?",
}

const LANGUAGES = [
  { value: "en", label: "English" },
  { value: "pt", label: "Portuguese" },
  { value: "es", label: "Spanish" },
]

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

  const [language, setLanguage] = useState("en")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const autoGenerateAttemptedRef = useRef(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  const { messages, isStreaming, error, readyToGenerate, sendMessage } =
    useIntakeChatStream()
  const visibleMessages = useMemo(() => [GREETING, ...messages], [messages])
  const hasUserMessage = messages.some((message) => message.role === "user")

  useEffect(() => {
    scrollRef.current?.scrollIntoView?.({ block: "end" })
  }, [visibleMessages])

  function handleBack() {
    if (folderPath) {
      navigate("/library", { state: { folderPath } })
      return
    }
    navigate("/library")
  }

  const handleGenerate = useCallback(async () => {
    if (!hasUserMessage || isSubmitting || isStreaming) return

    setIsSubmitting(true)
    setSubmitError(null)

    const transcript = messages.filter((message) => message.content.trim())

    try {
      const data = await apiFetch<StudyCreateResponse>("/studies/from-topic", {
        method: "POST",
        body: JSON.stringify({
          transcript,
          language,
          folder_id: folderId,
        }),
      })
      navigate(`/study/${data.study_id}`, {
        replace: true,
        state: { folderPath },
      })
    } catch (err) {
      setSubmitError(formatSubmitError(err))
      setIsSubmitting(false)
    }
  }, [
    folderId,
    folderPath,
    hasUserMessage,
    isStreaming,
    isSubmitting,
    language,
    messages,
    navigate,
  ])

  useEffect(() => {
    if (!readyToGenerate) {
      autoGenerateAttemptedRef.current = false
    }
  }, [readyToGenerate])

  useEffect(() => {
    if (
      !readyToGenerate ||
      !hasUserMessage ||
      isStreaming ||
      isSubmitting ||
      autoGenerateAttemptedRef.current
    ) {
      return
    }

    autoGenerateAttemptedRef.current = true
    const timeout = window.setTimeout(() => {
      void handleGenerate()
    }, 0)

    return () => window.clearTimeout(timeout)
  }, [
    handleGenerate,
    hasUserMessage,
    isStreaming,
    isSubmitting,
    readyToGenerate,
  ])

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
          <h1 className="text-2xl font-semibold text-fg">
            Learn Anything
          </h1>
        </div>

        <div className="flex gap-1.5">
          {LANGUAGES.map((lang) => (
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
      </header>

      <main className="flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto py-6">
          <div className="space-y-5">
            {visibleMessages.map((message, index) => (
              <ChatMessageBubble
                key={`${message.role}-${index}`}
                role={message.role}
                content={message.content}
                isStreaming={
                  isStreaming &&
                  index === visibleMessages.length - 1 &&
                  message.role === "assistant"
                }
              />
            ))}
            <div ref={scrollRef} />
          </div>
        </div>

        {(error || submitError) && (
          <p className="mb-3 rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-sm text-warning">
            {submitError ?? error}
          </p>
        )}

        <div className="shrink-0 overflow-hidden rounded-xl border border-edge bg-bg-elev">
          <ChatInput
            onSend={(message) => sendMessage(message, language)}
            isStreaming={isStreaming || isSubmitting || readyToGenerate}
            placeholder={
              isSubmitting || readyToGenerate
                ? "Creating your study..."
                : "Describe what you want to learn..."
            }
          />
        </div>

        <div className="mt-4 flex shrink-0 justify-end">
          <Button
            type="button"
            onClick={handleGenerate}
            disabled={!hasUserMessage || isSubmitting || isStreaming}
          >
            {isSubmitting && <Loader2 className="size-4 animate-spin" />}
            {isSubmitting
              ? "Creating study..."
              : submitError
                ? "Try again"
                : "Generate now"}
          </Button>
        </div>
      </main>
    </div>
  )
}
