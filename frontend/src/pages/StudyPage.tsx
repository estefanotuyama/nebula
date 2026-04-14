import { useEffect, useState } from "react"
import { useParams, useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import { apiFetch, type StudyDetail, type FolderPathItem } from "@/lib/api"
import { BlockRenderer } from "@/features/study/blocks/BlockRenderer"
import { useStudyStream, type StreamProgress } from "@/hooks/useStudyStream"

function LoadingSkeleton() {
  return (
    <div className="space-y-4">
      <div className="h-8 w-48 animate-pulse rounded bg-surface" />
      <div className="h-4 w-96 animate-pulse rounded bg-surface" />
      <div className="space-y-2">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="h-20 animate-pulse rounded-lg bg-surface" />
        ))}
      </div>
    </div>
  )
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="py-15 text-center">
      <p className="text-sm text-nebula-red">{message}</p>
    </div>
  )
}

function GenerationProgress({
  progress,
  thoughtSummary,
}: {
  progress: StreamProgress | null
  thoughtSummary: string | null
}) {
  const percent = progress?.progress ?? 0
  const displayMessage =
    progress?.step === "generating" && thoughtSummary
      ? thoughtSummary
      : progress?.message ?? "Starting..."

  return (
    <div className="rounded-xl bg-surface px-6 py-10 text-center">
      <p className="mb-1 text-sm font-medium text-foreground">{displayMessage}</p>
      <p className="mb-4 text-xs text-text-muted capitalize">{progress?.step ?? ""}</p>
      <div className="mx-auto h-1.5 max-w-xs rounded-full bg-border">
        <div
          className="h-full rounded-full bg-nebula-primary transition-all duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}

function ReadingProgress() {
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    function handleScroll() {
      const scrollTop = window.scrollY
      const docHeight = document.body.scrollHeight - window.innerHeight
      const scrollPercent = docHeight > 0 ? (scrollTop / docHeight) * 100 : 0
      setProgress(scrollPercent)
    }

    window.addEventListener("scroll", handleScroll, { passive: true })
    return () => window.removeEventListener("scroll", handleScroll)
  }, [])

  return (
    <div className="fixed left-0 right-0 top-0 z-50 h-1 bg-background">
      <div
        className="h-full bg-nebula-primary transition-all duration-150"
        style={{ width: `${progress}%` }}
      />
    </div>
  )
}

function Header({
  folderPath,
  study,
  onBack,
}: {
  folderPath: FolderPathItem[]
  study: StudyDetail
  onBack: () => void
}) {
  return (
    <div className="mb-6">
      <Button
        variant="ghost"
        size="sm"
        onClick={onBack}
        className="mb-4 pl-0 text-text-muted hover:text-foreground hover:pl-0"
      >
        ← Back
      </Button>

      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-2 text-xs text-text-muted">
          {folderPath.length > 0 && (
            <span>
              {folderPath.map((f) => f.name).join(" / ")}
              <span className="mx-1.5">/</span>
            </span>
          )}
          {study.total_slides !== null && (
            <>
              <span className="font-mono">{study.total_slides} slides</span>
              <span>·</span>
            </>
          )}
          <span className="font-mono">{study.language.toUpperCase()}</span>
        </div>
      </div>
    </div>
  )
}

function Summary({ summary }: { summary: string | null }) {
  if (!summary) return null

  return (
    <p className="mb-6 text-sm leading-relaxed text-text-secondary">{summary}</p>
  )
}

export default function StudyPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const [study, setStudy] = useState<StudyDetail | null>(null)
  const [folderPath, setFolderPath] = useState<FolderPathItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const isProcessing = study?.status === "processing"
  const {
    progress,
    thoughtSummary,
    isComplete: streamComplete,
    error: streamError,
  } = useStudyStream(id ?? "", isProcessing)

  useEffect(() => {
    if (!id) return

    async function fetchData() {
      try {
        setIsLoading(true)
        setError(null)

        const [studyData, pathData] = await Promise.all([
          apiFetch<StudyDetail>(`/studies/${id}`),
          apiFetch<FolderPathItem[]>(`/studies/${id}/path`),
        ])

        setStudy(studyData)
        setFolderPath(pathData)
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Failed to load study"
        if (message.includes("404")) {
          setError("Study not found")
        } else {
          setError(message)
        }
      } finally {
        setIsLoading(false)
      }
    }

    fetchData()
  }, [id])

  useEffect(() => {
    if (!streamComplete || !id) return

    async function refetch() {
      const studyData = await apiFetch<StudyDetail>(`/studies/${id}`)
      setStudy(studyData)
    }

    refetch()
  }, [streamComplete, id])

  if (isLoading) {
    return (
      <div className="mx-auto max-w-3xl py-8">
        <ReadingProgress />
        <LoadingSkeleton />
      </div>
    )
  }

  if (error || !study) {
    return (
      <div className="mx-auto max-w-3xl py-8">
        <ReadingProgress />
        <ErrorState message={error ?? "Study not found"} />
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl py-8">
      <ReadingProgress />
      <Header
        folderPath={folderPath}
        study={study}
        onBack={() => navigate(-1)}
      />
      <Summary summary={study.summary} />

      {isProcessing && !streamError && (
        <GenerationProgress progress={progress} thoughtSummary={thoughtSummary} />
      )}

      {streamError && (
        <ErrorState message={streamError} />
      )}

      {study.status === "failed" && !streamError && (
        <ErrorState message="Study generation failed" />
      )}

      {study.status === "ready" && study.blocks !== null && (
        <div className="space-y-4">
          {study.blocks.map((block, i) => (
            <BlockRenderer key={i} block={block} />
          ))}
        </div>
      )}
    </div>
  )
}