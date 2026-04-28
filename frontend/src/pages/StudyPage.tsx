import { useEffect, useMemo, useState } from "react"
import { useParams, useNavigate, useLocation } from "react-router"
import { MessageCircle, Trash2 } from "lucide-react"

import { apiFetch, type StudyDetail, type FolderPathItem } from "@/lib/api"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { BlockRenderer, type Block } from "@/features/study/blocks/BlockRenderer"
import { AnimatedBlock } from "@/features/study/blocks/AnimatedBlock"
import { deriveSectionColors } from "@/features/study/lib/sectionColors"
import { GenerationProgress } from "@/features/study/GenerationProgress"
import { ChatPanel } from "@/features/study/chat/ChatPanel"
import { ChatDock } from "@/features/study/chat/ChatDock"
import { useChatSessions } from "@/features/study/chat/useChatSessions"
import { StudyOutline } from "@/features/study/StudyOutline"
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
  onDelete,
}: {
  study: StudyDetail
  onDelete: () => void
}) {
  return (
    <header className="mb-6 flex items-start justify-between gap-4">
      <div className="min-w-0">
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
      </div>
      <div className="shrink-0 pt-1">
        <button
          onClick={onDelete}
          className="flex size-8 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface hover:text-nebula-rose"
          title="Delete study"
          aria-label="Delete study"
        >
          <Trash2 className="size-4" />
        </button>
      </div>
    </header>
  )
}

function StudyTopContext({
  backLabel,
  totalSlides,
  generatedAt,
  onBack,
}: {
  backLabel: string
  totalSlides: number | null
  generatedAt: string | null
  onBack: () => void
}) {
  const generatedLabel = formatGeneratedDate(generatedAt)

  return (
    <div className="flex flex-wrap items-center gap-3 px-6 pt-3 font-sans text-xs text-text-muted md:px-10 lg:px-14">
      <button
        type="button"
        onClick={onBack}
        className="transition-colors hover:text-foreground"
      >
        ← {backLabel}
      </button>
      {totalSlides !== null && (
        <>
          <span className="opacity-50">·</span>
          <span>{totalSlides} slides</span>
        </>
      )}
      {generatedLabel && (
        <>
          <span className="opacity-50">·</span>
          <span>{generatedLabel}</span>
        </>
      )}
    </div>
  )
}

function formatGeneratedDate(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null

  return `Generated ${new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(date)}`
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
      <div className="grid h-full grid-cols-1 lg:grid-cols-[minmax(0,1fr)_21rem]">
        <main className="relative flex min-h-0 flex-col overflow-hidden">
          <StudyTopContext
            backLabel={parentLabel}
            totalSlides={study.total_slides}
            generatedAt={study.generated_at}
            onBack={() => goToLibrary()}
          />

          <article
            ref={setReaderEl}
            className="min-h-0 flex-1 overflow-y-auto px-6 pb-14 pt-6 md:px-10 lg:px-14"
          >
            <div className="mx-auto w-full max-w-4xl">
              {study.status === "ready" && study.blocks !== null && tocSections.length > 0 && (
                <StudyOutline
                  sections={tocSections}
                  activeId={activeSectionId}
                  onJump={jumpToSection}
                />
              )}

              <StudyHeader
                study={study}
                onDelete={() => setIsDeleteOpen(true)}
              />

              {study.status === "ready" && study.blocks !== null && tocSections.length === 0 && (
                <p className="mb-6 rounded-lg border border-border-subtle bg-surface/40 px-4 py-3 text-sm text-text-muted">
                  Outline unavailable for this study.
                </p>
              )}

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
        </main>

        {isDesktop && (
          <aside className="border-l border-border-subtle">
            {canChat && id ? (
              <ChatDock
                activeSession={chatSessions.activeSession}
                stackedSessions={chatSessions.stackedSessions}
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
