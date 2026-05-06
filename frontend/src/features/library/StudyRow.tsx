import { Ellipsis, Pencil, Trash2 } from "lucide-react"

import {
    DropdownMenu,
    DropdownMenuItem,
    DropdownMenuPopup,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface StudyRowProps {
    id: string
    title: string | null
    summary: string | null
    totalSlides: number | null
    language: string
    createdAt: string
    progress?: number | null
    onClick: () => void
    onRename: (id: string, title: string) => void
    onDelete: (id: string, title: string) => void
}

function formatRelativeDate(iso: string): string {
    const date = new Date(iso)
    const now = new Date()
    const diffMs = now.getTime() - date.getTime()
    const diffHours = Math.floor(diffMs / (1000 * 60 * 60))
    const diffDays = Math.floor(diffHours / 24)
    if (diffHours < 1) return "Just now"
    if (diffHours < 24) return `${diffHours}h ago`
    if (diffDays === 1) return "Yesterday"
    if (diffDays < 7) return `${diffDays} days ago`
    if (diffDays < 14) return "1 week ago"
    if (diffDays < 30) return `${Math.floor(diffDays / 7)} weeks ago`
    return date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
}

export function StudyRow({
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
}: StudyRowProps) {
    const pct =
        progress != null ? Math.max(0, Math.min(1, progress)) * 100 : null
    const done = pct !== null && pct >= 100

    return (
        <div
            onClick={onClick}
            className="group grid cursor-pointer items-center gap-[18px] py-4 transition-colors"
            style={{
                gridTemplateColumns: "1fr 140px 100px 80px",
                borderBottom: "1px solid rgba(244, 245, 251, 0.05)",
            }}
        >
            <div className="min-w-0">
                <div
                    className="serif truncate text-fg"
                    style={{ fontSize: 17, letterSpacing: "-0.01em" }}
                >
                    {title ?? "Untitled"}
                </div>
                {summary && (
                    <div
                        className="mt-0.5 truncate text-fg-muted"
                        style={{ fontSize: 11.5 }}
                    >
                        {summary}
                    </div>
                )}
            </div>

            <div className="flex items-center gap-2">
                {pct !== null ? (
                    <>
                        <span
                            className="flex-1 overflow-hidden rounded-full"
                            style={{
                                height: 2,
                                background: "rgba(255, 255, 255, 0.06)",
                            }}
                        >
                            <span
                                className="block h-full"
                                style={{
                                    width: `${pct}%`,
                                    background: done
                                        ? "var(--correct)"
                                        : "rgba(255, 255, 255, 0.55)",
                                }}
                            />
                        </span>
                        <span
                            className="mono min-w-[28px] text-right"
                            style={{
                                fontSize: 10.5,
                                color: done
                                    ? "var(--correct)"
                                    : "var(--fg-muted)",
                            }}
                        >
                            {done ? "done" : `${Math.round(pct)}%`}
                        </span>
                    </>
                ) : (
                    <span
                        className="mono text-fg-faint"
                        style={{ fontSize: 10.5, letterSpacing: "0.06em" }}
                    >
                        {totalSlides !== null
                            ? `${totalSlides} ${totalSlides === 1 ? "slide" : "slides"}`
                            : ""}
                    </span>
                )}
            </div>

            <div
                className="mono text-fg-faint"
                style={{ fontSize: 10.5, letterSpacing: "0.06em" }}
            >
                {formatRelativeDate(createdAt)}
            </div>

            <div
                className="flex items-center justify-end gap-1 text-fg-faint"
                onClick={(e) => e.stopPropagation()}
            >
                <span
                    className="mono text-right"
                    style={{
                        fontSize: 10.5,
                        letterSpacing: "0.06em",
                    }}
                >
                    {language.toUpperCase()}
                </span>
                <DropdownMenu>
                    <DropdownMenuTrigger
                        className="flex size-7 items-center justify-center rounded-md text-fg-muted opacity-100 transition-opacity hover:bg-surface-2 hover:text-fg focus-visible:opacity-100 data-[popup-open]:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                        aria-label="Study options"
                    >
                        <Ellipsis className="size-4" />
                    </DropdownMenuTrigger>
                    <DropdownMenuPopup>
                        <DropdownMenuItem
                            onClick={() => onRename(id, title ?? "")}
                        >
                            <Pencil className="mr-2 inline size-3.5" />
                            Rename
                        </DropdownMenuItem>
                        <DropdownMenuItem
                            variant="destructive"
                            onClick={() =>
                                onDelete(id, title ?? "Untitled")
                            }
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
