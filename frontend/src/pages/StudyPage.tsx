import { useEffect, useMemo, useState } from "react"
import { useParams, useNavigate, useLocation } from "react-router"
import { ChevronRight, ListTree, MessageCircle, Trash2 } from "lucide-react"

import { apiFetch, type StudyDetail, type FolderPathItem } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { BlockRenderer, type Block } from "@/features/study/blocks/BlockRenderer"
import { AnimatedBlock } from "@/features/study/blocks/AnimatedBlock"
import { deriveSectionColors } from "@/features/study/lib/sectionColors"
import { GenerationProgress } from "@/features/study/GenerationProgress"
import { ChatPanel } from "@/features/study/chat/ChatPanel"
import { ChatDock } from "@/features/study/chat/ChatDock"
import { useChatSessions } from "@/features/study/chat/useChatSessions"
import { StudyToc } from "@/features/study/StudyToc"
import { deriveToc, useActiveSection } from "@/features/study/toc"
import { useStudyStream } from "@/hooks/useStudyStream"

function LoadingSkeleton() {
  return (
    <div className="mx-auto w-full max-w-3xl px-8 py-10">
      <div className="space-y-4">
        <div className="h-8 w-48 animate-pulse rounded bg-surface" />
        <div className="h-4 w-96 animate-pulse rounded bg-surface" />
        <div className="space-y-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="h-20 animate-pulse rounded-lg bg-surface" />
          ))}
        </div>
      </div>
    </div>
  )
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="mx-auto w-full max-w-3xl px-8 py-10">
      <div className="py-15 text-center">
        <p className="text-sm text-nebula-rose">{message}</p>
      </div>
    </div>
  )
}

function InlineError({ message }: { message: string }) {
  return (
    <div className="py-6 text-center">
      <p className="text-sm text-nebula-rose">{message}</p>
    </div>
  )
}

function useIsDesktop(query = "(min-width: 1024px)") {
  const [isDesktop, setIsDesktop] = useState(() => {
    if (typeof window === "undefined") return false
    return window.matchMedia(query).matches
  })

  useEffect(() => {
    if (typeof window === "undefined") return
    const media = window.matchMedia(query)

    function onChange(event: MediaQueryListEvent) {
      setIsDesktop(event.matches)
    }

    media.addEventListener("change", onChange)
    return () => media.removeEventListener("change", onChange)
  }, [query])

  return isDesktop
}

function StudyBlocks({
  blocks,
  onChatBlock,
}: {
  blocks: unknown[]
  onChatBlock?: (block: Block) => void
}) {
  const sectionColors = useMemo(
    () =>
      deriveSectionColors(
        blocks as { type: string; color?: string | null; level?: string | number }[],
      ),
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
              block={block as Block}
              blockIndex={i}
              sectionColor={sectionColors[i] ?? undefined}
              onChatBlock={onChatBlock}
            />
          </AnimatedBlock>
        )
      })}
    </>
  )
}

function StudyHeader({
  study,
  folderPath,
  onBack,
  onFolderClick,
  onDelete,
}: {
  study: StudyDetail
  folderPath: FolderPathItem[]
  onBack: () => void
  onFolderClick: (index: number) => void
  onDelete: () => void
}) {
  const hasFolderPath = folderPath.length > 0

  return (
    <header className="mb-6">
      <div className="mb-4 flex items-center justify-between gap-3">
        <button
          onClick={onBack}
          className="font-sans text-[11px] uppercase tracking-[0.14em] text-text-muted transition-colors hover:text-foreground"
        >
          ← Back
        </button>
        <button
          onClick={onDelete}
          className="flex size-8 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface hover:text-nebula-rose"
          title="Delete study"
          aria-label="Delete study"
        >
          <Trash2 className="size-4" />
        </button>
      </div>

      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-text-muted">
        {hasFolderPath && (
          <span className="flex flex-wrap items-center gap-1.5">
            {folderPath.map((folder, index) => (
              <span key={folder.id} className="flex items-center gap-1.5">
                {index > 0 && <span className="opacity-60">/</span>}
                <button
                  type="button"
                  onClick={() => onFolderClick(index)}
                  className="transition-colors hover:text-foreground"
                >
                  {folder.name}
                </button>
              </span>
            ))}
          </span>
        )}
        {hasFolderPath && (study.total_slides !== null || study.language) && (
          <span className="opacity-60">·</span>
        )}
        {study.total_slides !== null && (
          <>
            <span>{study.total_slides} slides</span>
            <span className="opacity-60">·</span>
          </>
        )}
        <span>{study.language.toUpperCase()}</span>
      </div>

      {study.title && (
        <h1 className="font-editorial text-[40px] leading-[1.1] font-normal tracking-[-0.025em] text-foreground">
          {study.title}
        </h1>
      )}
      {study.summary && (
        <p className="mt-2 max-w-2xl font-editorial text-[18px] leading-[1.5] italic text-text-secondary">
          {study.summary}
        </p>
      )}
    </header>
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
  const [chatBlockContext, setChatBlockContext] = useState<
    { id?: string; type: string } | null
  >(null)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [readerEl, setReaderEl] = useState<HTMLElement | null>(null)
  const [isOutlineCollapsed, setIsOutlineCollapsed] = useState(false)

  const isDesktop = useIsDesktop()
  const chatSessions = useChatSessions(id ?? "")

  const stateFolderPath: BreadcrumbSegment[] = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath ?? []

  function goToLibrary(upToIndex?: number) {
    const basePath: BreadcrumbSegment[] =
      stateFolderPath.length > 0
        ? stateFolderPath
        : [{ id: null, name: "Library" }, ...folderPath]

    const targetPath =
      upToIndex !== undefined ? basePath.slice(0, upToIndex + 1) : basePath
    navigate("/library", { state: { folderPath: targetPath } })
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
        const message = err instanceof Error ? err.message : "Failed to load study"
        setError(message.includes("404") ? "Study not found" : message)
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

  useEffect(() => {
    if (!isDesktop) return
    setIsChatOpen(false)
  }, [isDesktop])

  const blocks = useMemo(() => (study?.blocks ?? []) as unknown[], [study?.blocks])
  const tocSections = useMemo(
    () =>
      deriveToc(
        blocks as {
          type: string
          id?: string
          level?: 1 | 2 | 3 | "1" | "2" | "3"
          text?: string
        }[],
      ),
    [blocks],
  )
  const tocSectionIds = useMemo(
    () => tocSections.map((section) => section.id),
    [tocSections],
  )
  const activeSectionId = useActiveSection(
    tocSectionIds,
    readerEl,
  )

  if (isLoading) return <LoadingSkeleton />
  if (error || !study) return <ErrorState message={error ?? "Study not found"} />

  function jumpToSection(sectionId: string) {
    const node = document.getElementById(sectionId)
    if (!node) return
    node.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  const canChat = study.status === "ready" && study.blocks !== null
  const parentLabel = folderPath[folderPath.length - 1]?.name ?? "Library"

  return (
    <div className="h-dvh w-full">
      <div
        className={cn(
          "grid h-full grid-cols-1",
          isOutlineCollapsed
            ? "lg:grid-cols-[3rem_minmax(0,1fr)_21rem]"
            : "lg:grid-cols-[11rem_minmax(0,1fr)_21rem]",
        )}
      >
        <aside className="hidden border-r border-border-subtle lg:block">
          {isOutlineCollapsed ? (
            <div className="sticky top-0 flex h-dvh justify-center py-8">
              <button
                type="button"
                onClick={() => setIsOutlineCollapsed(false)}
                className="flex size-8 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface hover:text-foreground"
                aria-label="Show outline"
              >
                <ListTree className="size-4" />
              </button>
            </div>
          ) : study.status === "ready" && study.blocks !== null && tocSections.length > 0 ? (
            <StudyToc
              sections={tocSections}
              activeId={activeSectionId}
              onJump={jumpToSection}
              parentLabel={parentLabel}
              onBack={() => goToLibrary()}
              onCollapse={() => setIsOutlineCollapsed(true)}
            />
          ) : (
            <div className="sticky top-0 px-4 py-10">
              <button
                onClick={() => goToLibrary()}
                className="font-sans text-[11px] uppercase tracking-[0.14em] text-text-muted transition-colors hover:text-foreground"
              >
                ← {parentLabel}
              </button>
              <button
                type="button"
                onClick={() => setIsOutlineCollapsed(true)}
                className="mt-4 flex items-center gap-1 text-[11px] text-text-muted transition-colors hover:text-foreground"
              >
                <ChevronRight className="size-3.5 rotate-180" />
                Collapse
              </button>
            </div>
          )}
        </aside>

        <article
          ref={setReaderEl}
          className="overflow-y-auto px-6 pb-14 pt-8 md:px-10 lg:px-14"
        >
          <div className="mx-auto w-full max-w-3xl">
            <StudyHeader
              study={study}
              folderPath={folderPath}
              onBack={() => goToLibrary()}
              onFolderClick={(index) => goToLibrary(index + 1)}
              onDelete={() => setIsDeleteOpen(true)}
            />

            {isProcessing && !streamError && <GenerationProgress progress={progress} />}

            {streamError && <InlineError message={streamError} />}

            {study.status === "failed" && !streamError && (
              <InlineError message="Study generation failed" />
            )}

            {study.status === "ready" && study.blocks !== null && (
              <StudyBlocks
                blocks={blocks}
                onChatBlock={(block) => {
                  const blockContext = { id: block.id, type: block.type }
                  setChatBlockContext(blockContext)
                  if (!isDesktop) {
                    setIsChatOpen(true)
                  } else {
                    chatSessions.openBlockSession(blockContext)
                  }
                }}
              />
            )}
          </div>
        </article>

        {isDesktop && (
          <aside className="border-l border-border-subtle">
            {canChat && id ? (
              <ChatDock
                activeSession={chatSessions.activeSession}
                minimizedSessions={chatSessions.minimizedSessions}
                onNewChat={chatSessions.startNewSession}
                onMinimize={chatSessions.minimizeSession}
                onRestore={chatSessions.restoreSession}
                onClearContext={chatSessions.clearBlockContext}
                onSend={chatSessions.sendMessage}
              />
            ) : (
              <div className="flex h-full items-center justify-center px-6 text-center text-sm text-text-muted">
                Chat becomes available once study generation is complete.
              </div>
            )}
          </aside>
        )}
      </div>

      {canChat && !isDesktop && !isChatOpen && (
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

      {canChat && !isDesktop && isChatOpen && id && (
        <ChatPanel
          studyId={id}
          blockContext={chatBlockContext}
          onClose={() => setIsChatOpen(false)}
        />
      )}

      <DeleteStudyDialog
        study={
          isDeleteOpen
            ? { id: id!, title: study.title ?? study.source_filename }
            : null
        }
        onOpenChange={(open) => setIsDeleteOpen(open)}
        onDeleted={() =>
          navigate("/library", { state: { folderPath: stateFolderPath } })
        }
      />
    </div>
  )
}
