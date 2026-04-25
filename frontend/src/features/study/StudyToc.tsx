import { Check, ChevronLeft } from "lucide-react"
import type { TocSection } from "@/features/study/toc"
import { cn } from "@/lib/utils"

interface StudyTocProps {
  sections: TocSection[]
  activeId: string | null
  // Set of section ids the reader has scrolled past — drawn as "done".
  // Mostly cosmetic; we treat any section above the active one as read.
  onJump: (id: string) => void
  // Optional back link in the rail header (folder name + handler).
  parentLabel?: string | null
  onBack?: () => void
  onCollapse?: () => void
}

// v2: editorial table of contents.
// Lives in a fixed left rail next to the reading column. Highlights the
// current section with a violet bar, marks sections above it as read, and
// shows a tiny progress strip at the top.
export function StudyToc({
  sections,
  activeId,
  onJump,
  parentLabel,
  onBack,
  onCollapse,
}: StudyTocProps) {
  if (sections.length === 0) return null

  const activeIdx = activeId
    ? Math.max(0, sections.findIndex((s) => s.id === activeId))
    : 0
  const readCount = activeIdx
  const pct =
    sections.length > 0 ? (readCount / sections.length) * 100 : 0

  return (
    <nav
      aria-label="Table of contents"
      className="sticky top-0 flex max-h-dvh flex-col gap-4 overflow-y-auto px-4 py-10"
    >
      <div className="flex items-center justify-between gap-2">
        {parentLabel && onBack && (
          <button
            onClick={onBack}
            className="flex min-w-0 items-center gap-1.5 font-sans text-[11px] uppercase tracking-[0.14em] text-text-muted transition-colors hover:text-foreground"
          >
            <span aria-hidden>←</span>
            <span className="truncate">{parentLabel}</span>
          </button>
        )}
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            className="flex size-6 shrink-0 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface hover:text-foreground"
            aria-label="Collapse outline"
          >
            <ChevronLeft className="size-3.5" />
          </button>
        )}
      </div>

      {/* Outline header with progress */}
      <div className="px-1.5">
        <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-text-muted">
          Outline
        </p>
        <p className="font-sans text-[11px] text-text-muted">
          {readCount} of {sections.length} read
        </p>
        <div className="mt-2 h-[3px] overflow-hidden rounded-full bg-border">
          <div
            className="h-full bg-nebula-primary transition-[width] duration-300"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      <ol className="flex flex-col gap-0.5">
        {sections.map((s, i) => {
          const isActive = s.id === activeId
          const isDone = i < activeIdx
          return (
            <li key={s.id}>
              <button
                onClick={() => onJump(s.id)}
                className={cn(
                  "flex w-full items-center gap-2 border-l-2 py-1.5 pl-2 pr-1 text-left transition-colors",
                  // h2s sit slightly indented & smaller
                  s.level === 2 && "pl-4 text-[12px]",
                  s.level === 1 && "text-[12.5px]",
                  isActive
                    ? "border-nebula-primary font-semibold text-foreground"
                    : isDone
                      ? "border-transparent text-text-secondary hover:text-foreground"
                      : "border-transparent text-text-muted hover:text-text-secondary",
                )}
              >
                <span
                  className={cn(
                    "flex size-3.5 shrink-0 items-center justify-center rounded-full",
                    isDone
                      ? "bg-nebula-primary text-background"
                      : isActive
                        ? "border border-nebula-primary"
                        : "border border-border",
                  )}
                  aria-hidden
                >
                  {isDone && <Check className="size-2.5" strokeWidth={3} />}
                </span>
                <span className="truncate">{s.label}</span>
              </button>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
