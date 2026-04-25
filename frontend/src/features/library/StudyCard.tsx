import { Ellipsis, Pencil, Trash2 } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface StudyCardProps {
  id: string
  title: string | null
  summary: string | null
  totalSlides: number | null
  language: string
  createdAt: string
  // Optional progress (0–1). When omitted the bar is hidden.
  progress?: number | null
  onClick: () => void
  onRename: (id: string, title: string) => void
  onDelete: (id: string, title: string) => void
}

function formatDate(iso: string): string {
  const date = new Date(iso)
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
}

// v2: horizontal list-row layout.
// Studies are documents — they want a wide canvas for title + summary, not
// a square tile with truncated text. The new row shows:
//   [ accent rail ]  Title (editorial serif)        progress · slides · lang · date
//                    Summary line, two lines max
//
// The accent rail on the left turns the row into a scannable list while
// still giving each card a strong visual anchor.
export function StudyCard({
  id,
  title,
  summary,
  totalSlides,
  language,
  createdAt,
  progress,
  onClick,
  onRename,
  onDelete,
}: StudyCardProps) {
  const pct =
    progress != null ? Math.max(0, Math.min(1, progress)) * 100 : null

  return (
    <div
      onClick={onClick}
      className="group relative grid cursor-pointer grid-cols-[3px_1fr_auto] items-stretch gap-0 overflow-hidden rounded-xl border border-border bg-surface transition-all hover:border-nebula-primary/40 hover:bg-surface-hover"
    >
      {/* Accent rail */}
      <div className="bg-nebula-primary/0 transition-colors group-hover:bg-nebula-primary/70" />

      {/* Body */}
      <div className="min-w-0 px-5 py-4">
        <p className="truncate font-editorial text-[17px] font-medium leading-snug tracking-tight text-foreground">
          {title ?? "Untitled"}
        </p>
        {summary && (
          <p className="mt-1 line-clamp-2 text-[13px] leading-relaxed text-text-muted">
            {summary}
          </p>
        )}

        {/* Meta row — slide count, language, date. Progress bar slides in
            below when there's reading progress to show. */}
        <div className="mt-2.5 flex items-center gap-2">
          {totalSlides !== null && (
            <>
              <span className="font-sans text-[11px] text-text-muted">
                {totalSlides} slides
              </span>
              <span className="text-[10px] text-text-muted/60">·</span>
            </>
          )}
          <span className="font-sans text-[11px] uppercase tracking-wider text-text-muted">
            {language.toUpperCase()}
          </span>
          <span className="text-[10px] text-text-muted/60">·</span>
          <span className="font-sans text-[11px] text-text-muted">
            {formatDate(createdAt)}
          </span>
          {pct !== null && (
            <>
              <span className="ml-1 text-[10px] text-text-muted/60">·</span>
              <span className="font-sans text-[11px] text-nebula-primary">
                {Math.round(pct)}% read
              </span>
            </>
          )}
        </div>

        {pct !== null && pct > 0 && (
          <div className="mt-2 h-[2px] w-full overflow-hidden rounded-full bg-border">
            <div
              className="h-full bg-nebula-primary transition-all"
              style={{ width: `${pct}%` }}
            />
          </div>
        )}
      </div>

      {/* Trailing actions slot */}
      <div className="flex items-center px-3" onClick={(e) => e.stopPropagation()}>
        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex size-8 items-center justify-center rounded-md text-text-muted opacity-0 transition-opacity hover:bg-muted hover:text-foreground group-hover:opacity-100 data-[popup-open]:opacity-100"
            aria-label="Study options"
          >
            <Ellipsis className="size-4" />
          </DropdownMenuTrigger>
          <DropdownMenuPopup>
            <DropdownMenuItem onClick={() => onRename(id, title ?? "")}>
              <Pencil className="mr-2 inline size-3.5" />
              Rename
            </DropdownMenuItem>
            <DropdownMenuItem
              variant="destructive"
              onClick={() => onDelete(id, title ?? "Untitled")}
            >
              <Trash2 className="mr-2 inline size-3.5" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuPopup>
        </DropdownMenu>
      </div>
    </div>
  )
}
