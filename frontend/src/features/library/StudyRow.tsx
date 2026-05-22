import { Ellipsis, Pencil, Trash2 } from "lucide-react"

import {
    DropdownMenu,
    DropdownMenuItem,
    DropdownMenuPopup,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { formatRelativeTime } from "@/lib/format-time"

interface StudyRowProps {
    id: string
    title: string | null
    summary: string | null
    totalSlides: number | null
    /** Accepted for back-compat with current call sites; not rendered in v3. */
    language?: string
    createdAt: string
    progress?: number | null
    onClick: () => void
    onRename: (id: string, title: string) => void
    onDelete: (id: string, title: string) => void
}

const ROW_BG =
    "linear-gradient(90deg, rgba(255,255,255,0.04) 0%, rgba(255,255,255,0.012) 60%, rgba(255,255,255,0.004) 100%)"

const ROW_SHADOW =
    "inset 0 1px 0 rgba(255,255,255,0.07), inset 0 0 0 1px rgba(255,255,255,0.04)"

const ROW_SHADOW_HOVER =
    "inset 0 1px 0 rgba(255,255,255,0.12), inset 0 0 0 1px rgba(255,255,255,0.08)"

export function StudyRow({
    id,
    title,
    summary,
    totalSlides,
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
            className="group relative grid w-full cursor-pointer items-center gap-3 px-4 py-[14px] transition-shadow [grid-template-columns:1fr_32px] md:gap-6 md:[grid-template-columns:1fr_180px_96px_32px]"
            style={{
                borderRadius: 10,
                background: ROW_BG,
                backdropFilter: "blur(14px) saturate(150%)",
                WebkitBackdropFilter: "blur(14px) saturate(150%)",
                boxShadow: ROW_SHADOW,
            }}
            onMouseEnter={(e) => {
                ;(e.currentTarget as HTMLDivElement).style.boxShadow =
                    ROW_SHADOW_HOVER
            }}
            onMouseLeave={(e) => {
                ;(e.currentTarget as HTMLDivElement).style.boxShadow =
                    ROW_SHADOW
            }}
        >
            {/* title + summary */}
            <div className="min-w-0 pr-2">
                <div
                    className="truncate text-fg"
                    style={{
                        fontSize: 15,
                        fontWeight: 500,
                        letterSpacing: "-0.005em",
                        lineHeight: 1.3,
                    }}
                >
                    {title ?? "Untitled"}
                </div>
                {summary && (
                    <div
                        className="mt-0.5 truncate text-fg-muted"
                        style={{ fontSize: 12 }}
                    >
                        {summary}
                    </div>
                )}
            </div>

            {/* progress (or slide count if no progress) */}
            <div className="hidden items-center gap-2 md:flex">
                {pct !== null ? (
                    <>
                        <span
                            className="flex-1 overflow-hidden rounded-full"
                            style={{
                                height: 2,
                                background: "rgba(255,255,255,0.06)",
                            }}
                        >
                            <span
                                className="block h-full transition-[width]"
                                style={{
                                    width: `${pct}%`,
                                    background: done
                                        ? "var(--correct)"
                                        : "rgba(255,255,255,0.55)",
                                }}
                            />
                        </span>
                        <span
                            className="mono w-[34px] shrink-0 text-right"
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
                        style={{
                            fontSize: 10.5,
                            letterSpacing: "0.08em",
                            textTransform: "uppercase",
                        }}
                    >
                        {totalSlides !== null
                            ? `${totalSlides} ${totalSlides === 1 ? "slide" : "slides"}`
                            : ""}
                    </span>
                )}
            </div>

            {/* time */}
            <div
                className="hidden italic text-fg-faint md:block"
                style={{ fontSize: 12 }}
            >
                {formatRelativeTime(createdAt)}
            </div>

            {/* options menu */}
            <div
                className="flex items-center justify-end"
                onClick={(e) => e.stopPropagation()}
            >
                <DropdownMenu>
                    <DropdownMenuTrigger
                        className="flex size-7 items-center justify-center rounded-md text-fg-muted opacity-100 transition-opacity hover:bg-fg/10 hover:text-fg focus-visible:opacity-100 data-[popup-open]:opacity-100 md:opacity-0 md:group-hover:opacity-100"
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
