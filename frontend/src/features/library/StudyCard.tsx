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
  onClick: () => void
  onRename: (id: string, title: string) => void
  onDelete: (id: string, title: string) => void
}

function formatDate(iso: string): string {
  const date = new Date(iso)
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
}

export function StudyCard({
  id,
  title,
  summary,
  totalSlides,
  language,
  createdAt,
  onClick,
  onRename,
  onDelete,
}: StudyCardProps) {
  return (
    <div
      onClick={onClick}
      className="group relative flex min-h-[110px] cursor-pointer flex-col justify-between rounded-xl border border-border bg-surface p-5 transition-all hover:bg-surface-hover"
    >
      <div>
        <p className="text-[14.5px] font-semibold leading-tight text-foreground">
          {title ?? "Untitled"}
        </p>
        {summary && (
          <p className="mt-1 text-[12.5px] leading-relaxed text-text-muted">
            {summary}
          </p>
        )}
      </div>
      <div className="mt-3 flex items-center gap-2">
        {totalSlides !== null && (
          <>
            <span className="font-sans text-[10.5px] text-text-muted">
              {totalSlides} slides
            </span>
            <span className="text-[10px] text-text-muted">·</span>
          </>
        )}
        <span className="font-sans text-[10.5px] text-text-muted">
          {language.toUpperCase()}
        </span>
        <span className="text-[10px] text-text-muted">·</span>
        <span className="font-sans text-[10.5px] text-text-muted">
          {formatDate(createdAt)}
        </span>
      </div>

      <div
        className="absolute top-2 right-2 opacity-0 transition-opacity group-hover:opacity-100"
        onClick={(e) => e.stopPropagation()}
      >
        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex size-7 items-center justify-center rounded-md text-text-muted hover:bg-surface-hover hover:text-foreground"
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
