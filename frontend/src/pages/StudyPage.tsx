import { useEffect, useMemo, useRef, useState } from "react"
import { useParams, useNavigate, useLocation } from "react-router"
import {
  ArrowLeft,
  ChevronLeft,
  Ellipsis,
  MessageCircle,
  Pencil,
  Trash2,
} from "lucide-react"

import { Eyebrow, LumDivider, NebCard } from "@/components/atmosphere"
import { Sidebar } from "@/components/Sidebar"
import { sidebarWidth, useSidebarMode } from "@/components/sidebar-mode"
import { apiFetch, retryStudy, type StudyDetail, type FolderPathItem } from "@/lib/api"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { RenameStudyDialog } from "@/features/library/RenameStudyDialog"
import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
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
      <LumDivider strength="faint" />
      <div className="mt-8 space-y-4">
        <NebCard padding="20px 22px" className="study-skeleton-pulse" />
        <NebCard padding="20px 22px" className="study-skeleton-pulse" />
        <NebCard padding="20px 22px" className="study-skeleton-pulse" />
      </div>
    </div>
  )
}

function ErrorState({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div className="mx-auto w-full max-w-2xl px-8 py-16">
      <NebCard
        padding="22px 24px"
        style={{
          boxShadow:
            "inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 0 40px -8px var(--warning-soft), 0 30px 80px -40px rgba(0, 0, 0, 0.6)",
        }}
      >
        <Eyebrow>Error</Eyebrow>
        <p
          className="serif mt-2 text-fg"
          style={{ fontSize: 17, lineHeight: 1.5 }}
        >
          {message}
        </p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-4 rounded-full px-4 py-1.5 text-fg transition-colors hover:bg-fg/10"
            style={{
              fontSize: 13,
              boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
            }}
          >
            Try again
          </button>
        )}
      </NebCard>
    </div>
  )
}

function InlineError({
  message,
  onRetry,
  onStartOver,
  isRetrying,
}: {
  message: string
  onRetry?: () => void
  onStartOver?: () => void
  isRetrying?: boolean
}) {
  return (
    <div className="my-5">
      <NebCard
        padding="18px 20px"
        style={{
          boxShadow:
            "inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 0 40px -8px var(--warning-soft), 0 30px 80px -40px rgba(0, 0, 0, 0.6)",
        }}
      >
        <Eyebrow>Error</Eyebrow>
        <p
          className="serif mt-1.5 text-fg-secondary"
          style={{ fontSize: 14.5, lineHeight: 1.55 }}
        >
          {message}
        </p>
        {(onRetry || onStartOver) && (
          <div className="mt-4 flex gap-2">
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                disabled={isRetrying}
                className="rounded-full px-4 py-1.5 text-fg transition-colors hover:bg-fg/10 disabled:opacity-50"
                style={{
                  fontSize: 13,
                  boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
                }}
              >
                {isRetrying ? "Retrying…" : "Retry generation"}
              </button>
            )}
            {onStartOver && (
              <button
                type="button"
                onClick={onStartOver}
                className="rounded-full px-4 py-1.5 text-fg-muted transition-colors hover:text-fg"
                style={{ fontSize: 13 }}
              >
                Start over
              </button>
            )}
          </div>
        )}
      </NebCard>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="my-10 flex justify-center">
      <NebCard padding="22px 28px">
        <p
          className="serif italic text-fg-muted"
          style={{ fontSize: 16, lineHeight: 1.55 }}
        >
          Nothing here yet.
        </p>
      </NebCard>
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

function StudyHeader({ study }: { study: StudyDetail }) {
  return (
    <header className="mb-8">
      {study.title && (
        <h1
          className="serif text-fg"
          style={{
            fontSize: 44,
            lineHeight: 1.1,
            fontWeight: 400,
            letterSpacing: "-0.025em",
          }}
        >
          {study.title}
        </h1>
      )}
      {study.summary && (
        <p
          className="mt-4 max-w-2xl text-fg-secondary"
          style={{ fontSize: 16, lineHeight: 1.65 }}
        >
          {study.summary}
        </p>
      )}
    </header>
  )
}

function StudyMetaEyebrow({
  parentLabel,
  totalSlides,
}: {
  parentLabel: string
  totalSlides: number | null
}) {
  const segments: string[] = []
  if (parentLabel) segments.push(parentLabel)
  if (totalSlides !== null) {
    segments.push(`${totalSlides} ${totalSlides === 1 ? "slide" : "slides"}`)
  }
  if (segments.length === 0) return null

  return (
    <Eyebrow className="mb-6">
      {segments.map((s, i) => (
        <span key={i}>
          {i > 0 && (
            <span aria-hidden style={{ margin: "0 0.6em" }}>
              —
            </span>
          )}
          {s}
        </span>
      ))}
    </Eyebrow>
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
  const [isRetrying, setIsRetrying] = useState(false)
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [isTutorCollapsed, setIsTutorCollapsed] = useState(false)
  const [chatBlockContext, setChatBlockContext] = useState<
    { id?: string; type: string } | null
  >(null)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [isRenameOpen, setIsRenameOpen] = useState(false)
  const [readerEl, setReaderEl] = useState<HTMLElement | null>(null)

  const isDesktop = useIsDesktop()
  const [sidebarMode] = useSidebarMode()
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

  async function handleRetry() {
    if (!id || isRetrying) return
    setIsRetrying(true)
    try {
      await retryStudy(id)
      // Clear stream state so the prior failed run's error doesn't leak into
      // the new SSE subscription that fires once status becomes "processing".
      resetStream()
      const studyData = await apiFetch<StudyDetail>(`/studies/${id}`)
      setStudy(studyData)
    } catch (err) {
      const message = err instanceof Error ? err.message : "Retry failed"
      setError(message)
    } finally {
      setIsRetrying(false)
    }
  }

  const isProcessing = study?.status === "processing"
  const {
    progress,
    isComplete: streamComplete,
    error: streamError,
    reset: resetStream,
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

  useEffect(() => {
    setIsTutorCollapsed(false)
  }, [id])

  useEffect(() => {
    if (isDesktop) setIsTutorCollapsed(false)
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

  const contentContainerRef = useRef<HTMLDivElement>(null)
  const chatAsideRef = useRef<HTMLElement>(null)
  const mainRef = useRef<HTMLElement>(null)
  const canChat = study !== null && study.status === "ready" && study.blocks !== null

  // Mirror the chat panel's width onto main's right padding via direct DOM
  // mutation. Going through React state would re-render the whole page on
  // every ResizeObserver tick and make dragging feel laggy.
  useEffect(() => {
    const main = mainRef.current
    const aside = chatAsideRef.current
    if (!main) return
    if (!aside) {
      main.style.paddingRight = "0px"
      return
    }

    function update() {
      if (main && aside) {
        main.style.paddingRight = `${aside.offsetWidth}px`
      }
    }

    update()
    const ro = new ResizeObserver(update)
    ro.observe(aside)
    return () => ro.disconnect()
  }, [isDesktop, canChat, isTutorCollapsed])

  if (isLoading) return <LoadingSkeleton />
  if (error || !study)
    return (
      <ErrorState
        message={error ?? "Study not found"}
        onRetry={() => goToLibrary()}
      />
    )

  function jumpToSection(sectionId: string) {
    const node = document.getElementById(sectionId)
    if (!node) return
    node.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  const parentLabel = folderPath[folderPath.length - 1]?.name ?? "Library"
  const showOutline =
    study.status === "ready" &&
    study.blocks !== null &&
    tocSections.length > 0

  const showTutorReopen = isDesktop && canChat && isTutorCollapsed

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
      <div ref={contentContainerRef} className="relative h-full min-w-0 flex-1 overflow-hidden">
        <main
          ref={mainRef}
          className="relative flex h-full min-h-0 flex-col overflow-hidden"
        >
          {/* Top chrome — never scrolls */}
          <div className="shrink-0 px-6 pt-14 pb-3 md:px-10 md:py-3 lg:px-14">
            <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-4">
              <button
                type="button"
                onClick={() => goToLibrary()}
                className="inline-flex shrink-0 items-center gap-1.5 text-fg-muted transition-colors hover:text-fg"
                style={{ fontSize: 12.5 }}
              >
                <ArrowLeft className="size-3" strokeWidth={2} />
                {parentLabel}
              </button>

              {showOutline && (
                <div className="contents max-md:hidden">
                  <StudyOutline
                    sections={tocSections}
                    activeId={activeSectionId}
                    onJump={jumpToSection}
                  />
                </div>
              )}

              <div className="flex shrink-0 items-center gap-1">
                <DropdownMenu>
                  <DropdownMenuTrigger
                    className="flex size-7 shrink-0 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
                    aria-label="Study options"
                  >
                    <Ellipsis className="size-4" />
                  </DropdownMenuTrigger>
                  <DropdownMenuPopup>
                    <DropdownMenuItem onClick={() => setIsRenameOpen(true)}>
                      <Pencil className="mr-2 inline size-3.5" />
                      Rename
                    </DropdownMenuItem>
                    <DropdownMenuItem variant="destructive" onClick={() => setIsDeleteOpen(true)}>
                      <Trash2 className="mr-2 inline size-3.5" />
                      Delete
                    </DropdownMenuItem>
                  </DropdownMenuPopup>
                </DropdownMenu>
              </div>
            </div>
          </div>

          <article
            ref={setReaderEl}
            className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-6 pb-14 md:px-10 lg:px-14"
          >
            <div className="relative mx-auto w-full max-w-3xl">
              <StudyMetaEyebrow
                parentLabel={parentLabel}
                totalSlides={study.total_slides}
              />

              <StudyHeader study={study} />

              {study.status === "ready" &&
                study.blocks !== null &&
                tocSections.length === 0 && (
                  <p
                    className="mb-6 rounded-md px-4 py-3 text-fg-muted"
                    style={{
                      fontSize: 13,
                      background: "rgba(244, 245, 251, 0.03)",
                    }}
                  >
                    Outline unavailable for this study.
                  </p>
                )}

              {isProcessing && !streamError && (
                <GenerationProgress progress={progress} />
              )}

              {streamError && (
                <InlineError
                  message={streamError}
                  onRetry={handleRetry}
                  onStartOver={() => goToLibrary()}
                  isRetrying={isRetrying}
                />
              )}

              {study.status === "failed" && !streamError && (
                <InlineError
                  message="Study generation failed"
                  onRetry={handleRetry}
                  onStartOver={() => goToLibrary()}
                  isRetrying={isRetrying}
                />
              )}

              {study.status === "ready" &&
                study.blocks !== null &&
                (blocks.length === 0 ? (
                  <EmptyState />
                ) : (
                  <StudyBlocks
                    blocks={blocks}
                    onChatBlock={(block) => {
                      const blockContext = { id: block.id, type: block.type }
                      setChatBlockContext(blockContext)
                      setIsTutorCollapsed(false)
                      if (!isDesktop) {
                        setIsChatOpen(true)
                      } else {
                        chatSessions.openBlockSession(blockContext)
                      }
                    }}
                  />
                ))}
            </div>
          </article>
        </main>

        {isDesktop && canChat && id && !isTutorCollapsed && (
          <aside
            ref={chatAsideRef}
            className="absolute inset-y-0 right-0 z-20 flex min-h-0 flex-col overflow-hidden"
          >
            <ChatDock
              activeSession={chatSessions.activeSession}
              stackedSessions={chatSessions.stackedSessions}
              onNewChat={chatSessions.startNewSession}
              onMinimize={chatSessions.minimizeSession}
              onRestore={chatSessions.restoreSession}
              onRename={chatSessions.renameSession}
              onDelete={chatSessions.deleteSession}
              onClearContext={chatSessions.clearBlockContext}
              onSend={chatSessions.sendMessage}
              onCollapse={() => setIsTutorCollapsed(true)}
            />
          </aside>
        )}

        {showTutorReopen && (
          // Same screen position as the chat panel's collapse button (top: pt-3.5
          // = 14px, right: px-5 = 20px), just with the chevron flipped. Stays
          // put — only the arrow direction changes.
          <button
            type="button"
            onClick={() => setIsTutorCollapsed(false)}
            className="absolute z-20 flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg"
            style={{ top: 14, right: 20 }}
            aria-label="Show tutor"
            title="Show tutor"
          >
            <ChevronLeft className="size-3.5" strokeWidth={1.75} />
          </button>
        )}

        {isDesktop && !canChat && (
          <aside
            className="absolute inset-y-0 right-0 flex w-80 items-center justify-center px-6 text-center text-fg-muted"
            style={{ fontSize: 12.5 }}
          >
            Tutor unlocks once generation completes.
          </aside>
        )}
      </div>

      {canChat && !isDesktop && !isChatOpen && (
        <button
          type="button"
          onClick={() => {
            setChatBlockContext(null)
            setIsChatOpen(true)
          }}
          className="fixed bottom-6 right-6 z-30 flex size-12 items-center justify-center rounded-full bg-fg text-bg shadow-lg transition-transform hover:scale-105 active:scale-95"
          aria-label="Ask AI"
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

      <RenameStudyDialog
        study={
          isRenameOpen
            ? { id: id!, title: study.title ?? "" }
            : null
        }
        onOpenChange={(open) => setIsRenameOpen(open)}
        onRenamed={(_id, newTitle) => setStudy((s) => s ? { ...s, title: newTitle } : s)}
      />

      <DeleteStudyDialog
        study={
          isDeleteOpen
            ? { id: id!, title: study.title ?? study.source_filename ?? "Untitled" }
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
