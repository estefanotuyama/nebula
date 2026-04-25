import { Ellipsis, Folder, Pencil, Trash2 } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { folderAccent } from "@/features/library/folderAccent"
import { cn } from "@/lib/utils"

interface FolderCardProps {
  id: string
  name: string
  itemCount: number
  onClick: () => void
  onRename: (id: string, name: string) => void
  onDelete: (id: string, name: string) => void
}

// v2: tinted card. Each folder gets a stable accent hue (drawn from a
// 5-swatch nebula palette) so a library full of folders becomes scannable
// at a glance — instead of a wall of identical surface-tone tiles.
//
// Layout: filled folder glyph in the accent color, generous title type,
// item count tucked at the bottom in muted text. Hover slightly lifts and
// brightens the tint.
export function FolderCard({
  id,
  name,
  itemCount,
  onClick,
  onRename,
  onDelete,
}: FolderCardProps) {
  const accent = folderAccent(id)

  return (
    <div
      onClick={onClick}
      className={cn(
        "group relative flex min-h-[124px] cursor-pointer flex-col justify-between overflow-hidden rounded-xl border p-5 transition-all hover:-translate-y-0.5 hover:bg-surface-hover hover:shadow-lg hover:shadow-black/20",
        accent.card,
      )}
    >
      {/* Soft corner glow — purely decorative, reinforces the swatch hue */}
      <div
        className={cn(
          "pointer-events-none absolute -right-8 -top-8 size-24 rounded-full opacity-50 blur-2xl",
          accent.glow,
        )}
      />

      <div className="relative">
        <Folder
          className={cn("mb-3 size-5", accent.icon)}
          fill="currentColor"
          fillOpacity={0.18}
        />
        <p className="font-heading text-[17px] font-medium leading-tight tracking-tight text-foreground">
          {name}
        </p>
      </div>

      <p className="relative mt-2 font-sans text-[11px] tracking-wide text-text-muted">
        {itemCount} {itemCount === 1 ? "item" : "items"}
      </p>

      <div
        className="absolute right-2 top-2 opacity-0 transition-opacity group-hover:opacity-100"
        onClick={(e) => e.stopPropagation()}
      >
        <DropdownMenu>
          <DropdownMenuTrigger
            className="flex size-7 items-center justify-center rounded-md text-text-muted hover:bg-surface-hover hover:text-foreground"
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
