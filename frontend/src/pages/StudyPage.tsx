import { useEffect, useMemo, useState } from "react"
import { useParams, useNavigate, useLocation } from "react-router"
import { MessageCircle, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  DialogRoot,
  DialogPopup,
  DialogTitle,
  DialogDescription,
  DialogClose,
} from "@/components/ui/dialog"
import { apiFetch, deleteStudy, type StudyDetail, type FolderPathItem } from "@/lib/api"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { BlockRenderer, type Block } from "@/features/study/blocks/BlockRenderer"
import { AnimatedBlock } from "@/features/study/blocks/AnimatedBlock"
import { deriveSectionColors } from "@/features/study/lib/sectionColors"
import { GenerationProgress } from "@/features/study/GenerationProgress"
import { ChatPanel } from "@/features/study/chat/ChatPanel"
import { useStudyStream } from "@/hooks/useStudyStream"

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
      <p className="text-sm text-nebula-rose">{message}</p>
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
        className="relative h-full bg-nebula-primary transition-all duration-150"
        style={{ width: `${progress}%` }}
      >
        {progress > 0 && progress < 100 && (
          <div className="absolute right-0 top-1/2 h-3 w-6 -translate-y-1/2 rounded-full bg-nebula-primary/60 blur-md" />
        )}
      </div>
    </div>
  )
}

function Header({
  folderPath,
  study,
  onBack,
  onFolderClick,
  onDelete,
}: {
  folderPath: FolderPathItem[]
  study: StudyDetail
  onBack: () => void
  onFolderClick: (folder: FolderPathItem, index: number) => void
  onDelete: () => void
}) {
  return (
    <div className="mb-6">
      <div className="mb-4 flex items-center justify-between">
        <Button
          variant="ghost"
          size="sm"
          onClick={onBack}
          className="pl-0 text-text-muted hover:text-foreground hover:pl-0"
        >
          ← Back
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={onDelete}
          className="text-text-muted hover:text-nebula-rose"
          title="Delete study"
        >
          <Trash2 className="size-4" />
        </Button>
      </div>

      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-2 text-xs text-text-muted">
          {folderPath.length > 0 && (
            <span className="flex items-center gap-1">
              {folderPath.map((f, i) => (
                <span key={f.id} className="flex items-center gap-1">
                  {i > 0 && <span>/</span>}
                  <button
                    onClick={() => onFolderClick(f, i)}
                    className="hover:text-foreground transition-colors"
                  >
                    {f.name}
                  </button>
                </span>
              ))}
              <span>/</span>
            </span>
          )}
          {study.total_slides !== null && (
            <>
              <span className="font-sans">{study.total_slides} slides</span>
              <span>·</span>
            </>
          )}
          <span className="font-sans">{study.language.toUpperCase()}</span>
        </div>
      </div>
    </div>
  )
}

function StudyTitle({ title }: { title: string | null }) {
  if (!title) return null

  return (
    <h1 className="mb-2 text-[24px] font-semibold leading-[32px] text-foreground">
      {title}
    </h1>
  )
}

function StudyBlocks({
  blocks,
  onChatBlock,
}: {
  blocks: unknown[]
  onChatBlock?: (block: Block) => void
}) {
  const sectionColors = useMemo(
    () => deriveSectionColors(blocks as { type: string; color?: string | null; level?: string | number }[]),
    [blocks],
  )

  return (
    <>
      {blocks.map((block, i) => {
        const blockId = (block as { id?: string }).id ?? `block-${i}`
        const blockType = (block as { type: string }).type
        return (
          <AnimatedBlock key={blockId} blockType={blockType}>
            <BlockRenderer
              block={block}
              sectionColor={sectionColors[i] ?? undefined}
              onChatBlock={onChatBlock}
            />
          </AnimatedBlock>
        )
      })}
    </>
  )
}

export default function StudyPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const location = useLocation()

  const [study, setStudy] = useState<StudyDetail | null>(null)
  const [folderPath, setFolderPath] = useState<FolderPathItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [chatBlockContext, setChatBlockContext] = useState<{ id?: string; type: string } | null>(null)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [isDeleting, setIsDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  // The folder path passed via router state (from LibraryPage) is used to
  // restore context for back navigation and clickable breadcrumb segments.
  const stateFolderPath: BreadcrumbSegment[] = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath ?? []

  function goToLibrary(upToIndex?: number) {
    // Prefer the router state path (set by LibraryPage when navigating here).
    // Fall back to the API-provided folderPath so breadcrumb clicks work even
    // when the user arrives via a direct URL with no router state.
    const basePath: BreadcrumbSegment[] =
      stateFolderPath.length > 0
        ? stateFolderPath
        : [{ id: null, name: "Library" }, ...folderPath]

    const targetPath =
      upToIndex !== undefined ? basePath.slice(0, upToIndex + 1) : basePath
    navigate("/library", { state: { folderPath: targetPath } })
  }

  async function handleDelete() {
    if (!id) return
    setIsDeleting(true)
    setDeleteError(null)
    try {
      await deleteStudy(id)
      navigate("/library", { state: { folderPath: stateFolderPath } })
    } catch {
      setIsDeleting(false)
      setDeleteError("Failed to delete study. Please try again.")
    }
  }

  const isProcessing = study?.status === "processing"
  const {
    progress,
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
        onBack={() => goToLibrary()}
        onFolderClick={(_, i) => goToLibrary(i)}
        onDelete={() => setIsDeleteOpen(true)}
      />
      <StudyTitle title={study.title} />

      {isProcessing && !streamError && (
        <GenerationProgress progress={progress} />
      )}

      {streamError && (
        <ErrorState message={streamError} />
      )}

      {study.status === "failed" && !streamError && (
        <ErrorState message="Study generation failed" />
      )}

      {study.status === "ready" && study.blocks !== null && (
        <StudyBlocks
          blocks={study.blocks}
          onChatBlock={(block) => {
            setChatBlockContext({ id: block.id, type: block.type })
            setIsChatOpen(true)
          }}
        />
      )}

      {/* Chat FAB */}
      {study.status === "ready" && !isChatOpen && (
        <button
          onClick={() => {
            setChatBlockContext(null)
            setIsChatOpen(true)
          }}
          className="fixed bottom-6 right-6 z-30 flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg transition-transform hover:scale-105 active:scale-95"
          title="Ask AI"
        >
          <MessageCircle className="size-5" />
        </button>
      )}

      {/* Chat Panel */}
      {isChatOpen && id && (
        <ChatPanel
          studyId={id}
          blockContext={chatBlockContext}
          onClose={() => setIsChatOpen(false)}
        />
      )}

      {/* Delete confirmation */}
      <DialogRoot
        open={isDeleteOpen}
        onOpenChange={(open) => {
          setIsDeleteOpen(open)
          if (!open) setDeleteError(null)
        }}
      >
        <DialogPopup>
          <DialogTitle className="mb-2 text-base font-semibold text-foreground">
            Delete study
          </DialogTitle>
          <DialogDescription className="text-sm text-text-secondary">
            "{study.title ?? study.source_filename}" will be permanently deleted. This
            cannot be undone.
          </DialogDescription>
          {deleteError && (
            <p className="mt-2 text-[13px] text-nebula-rose">{deleteError}</p>
          )}
          <div className="mt-4 flex justify-end gap-2">
            <DialogClose
              render={
                <Button type="button" variant="outline" disabled={isDeleting}>
                  Cancel
                </Button>
              }
            />
            <Button variant="destructive" onClick={handleDelete} disabled={isDeleting}>
              {isDeleting ? "Deleting…" : "Delete"}
            </Button>
          </div>
        </DialogPopup>
      </DialogRoot>
    </div>
  )
}
