import { Ellipsis, Pencil, Trash2 } from "lucide-react"

import { Eyebrow } from "@/components/atmosphere"
import {
    DropdownMenu,
    DropdownMenuItem,
    DropdownMenuPopup,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface FolderTileProps {
    id: string
    name: string
    itemCount: number
    onClick: () => void
    onRename: (id: string, name: string) => void
    onDelete: (id: string, name: string) => void
}

const TILE_BG = `
    radial-gradient(140% 100% at 0% 0%, rgba(255,255,255,0.04), transparent 55%),
    radial-gradient(120% 80% at 100% 100%, rgba(180,200,255,0.04), transparent 60%),
    rgba(255, 255, 255, 0.02)
`.trim()

const TILE_SHADOW =
    "inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 30px 80px -40px rgba(0, 0, 0, 0.6)"

const TILE_SHADOW_HOVER =
    "inset 0 0 0 1px rgba(255, 255, 255, 0.10), 0 40px 120px -50px rgba(0, 0, 0, 0.7)"

export function FolderTile({
    id,
    name,
    itemCount,
    onClick,
    onRename,
    onDelete,
}: FolderTileProps) {
    return (
        <div
            onClick={onClick}
            className="group relative flex min-h-[150px] cursor-pointer flex-col overflow-hidden transition-shadow"
            style={{
                borderRadius: 14,
                padding: "26px 22px 22px",
                background: TILE_BG,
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
            <Eyebrow>
                {String(itemCount).padStart(2, "0")}{" "}
                {itemCount === 1 ? "item" : "items"}
            </Eyebrow>
            <div
                className="serif mt-3.5 text-fg"
                style={{
                    fontSize: 22,
                    letterSpacing: "-0.015em",
                    lineHeight: 1.2,
                }}
            >
                {name}
            </div>

            <div
                className="absolute right-2 top-2 opacity-100 transition-opacity focus-within:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                onClick={(e) => e.stopPropagation()}
            >
                <DropdownMenu>
                    <DropdownMenuTrigger
                        className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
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
