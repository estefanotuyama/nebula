import { Ellipsis, Pencil, Trash2 } from "lucide-react"

import { Eyebrow } from "@/components/atmosphere"
import {
    DropdownMenu,
    DropdownMenuItem,
    DropdownMenuPopup,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { formatRelativeTime } from "@/lib/format-time"

interface FolderTileProps {
    id: string
    name: string
    studyCount: number
    subfolderCount: number
    updatedAt?: string
    onClick: () => void
    onRename: (id: string, name: string) => void
    onDelete: (id: string, name: string) => void
}

/**
 * Pick the most relevant count to display in the tile eyebrow.
 * Prefer studies when present (the user came here for studies); fall back to
 * subfolder count when the folder only contains nested folders; show "Empty"
 * only when the folder really has nothing inside it.
 */
function eyebrowLabel(studyCount: number, subfolderCount: number): string {
    if (studyCount > 0) {
        return `${String(studyCount).padStart(2, "0")} ${studyCount === 1 ? "study" : "studies"}`
    }
    if (subfolderCount > 0) {
        return `${String(subfolderCount).padStart(2, "0")} ${subfolderCount === 1 ? "subfolder" : "subfolders"}`
    }
    return "Empty"
}

const TILE_BG =
    "linear-gradient(155deg, rgba(255,255,255,0.05) 0%, rgba(255,255,255,0.015) 65%, rgba(255,255,255,0.005) 100%)"

const TILE_SHADOW =
    "inset 0 1px 0 rgba(255,255,255,0.10), inset 0 0 0 1px rgba(255,255,255,0.05)"

const TILE_SHADOW_HOVER =
    "inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.09)"

export function FolderTile({
    id,
    name,
    studyCount,
    subfolderCount,
    updatedAt,
    onClick,
    onRename,
    onDelete,
}: FolderTileProps) {
    return (
        <div
            onClick={onClick}
            className="group relative flex min-h-[120px] cursor-pointer flex-col transition-shadow"
            style={{
                borderRadius: 12,
                padding: "16px 18px 14px",
                background: TILE_BG,
                backdropFilter: "blur(16px) saturate(160%)",
                WebkitBackdropFilter: "blur(16px) saturate(160%)",
                boxShadow: TILE_SHADOW,
            }}
            onMouseEnter={(e) => {
                ;(e.currentTarget as HTMLDivElement).style.boxShadow =
                    TILE_SHADOW_HOVER
            }}
            onMouseLeave={(e) => {
                ;(e.currentTarget as HTMLDivElement).style.boxShadow =
                    TILE_SHADOW
            }}
        >
            {/* top eyebrow */}
            <Eyebrow>{eyebrowLabel(studyCount, subfolderCount)}</Eyebrow>

            {/* folder name */}
            <div
                className="mt-3 break-words text-fg"
                style={{
                    fontSize: 18,
                    fontWeight: 500,
                    letterSpacing: "-0.01em",
                    lineHeight: 1.25,
                }}
            >
                {name}
            </div>

            {/* spacer */}
            <div className="flex-1" />

            {/* meta */}
            {updatedAt && (
                <div
                    className="mt-3 italic text-fg-faint"
                    style={{ fontSize: 12 }}
                >
                    Updated {formatRelativeTime(updatedAt)}
                </div>
            )}

            {/* options menu */}
            <div
                className="absolute right-2 top-2 opacity-100 transition-opacity focus-within:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                onClick={(e) => e.stopPropagation()}
            >
                <DropdownMenu>
                    <DropdownMenuTrigger
                        className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/10 hover:text-fg data-[popup-open]:bg-fg/10 data-[popup-open]:text-fg"
                        aria-label="Folder options"
                    >
                        <Ellipsis className="size-4" />
                    </DropdownMenuTrigger>
                    <DropdownMenuPopup>
                        <DropdownMenuItem onClick={() => onRename(id, name)}>
                            <Pencil className="mr-2 inline size-3.5" />
                            Rename
                        </DropdownMenuItem>
                        <DropdownMenuItem
                            variant="destructive"
                            onClick={() => onDelete(id, name)}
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
