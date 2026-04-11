import { Ellipsis, Folder, Pencil, Trash2 } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface FolderCardProps {
  id: string
  name: string
  itemCount: number
  onClick: () => void
  onRename: (id: string, name: string) => void
  onDelete: (id: string, name: string) => void
}

export function FolderCard({
  id,
  name,
  itemCount,
  onClick,
  onRename,
  onDelete,
}: FolderCardProps) {
  return (
    <div
      onClick={onClick}
      className="group relative flex min-h-[110px] cursor-pointer flex-col justify-between rounded-xl border border-border bg-surface p-5 transition-all hover:bg-surface-hover"
    >
      <div>
        <Folder className="mb-2.5 size-5 text-text-muted opacity-50" />
        <p className="text-[15px] font-semibold text-foreground">{name}</p>
      </div>
      <p className="mt-2 font-mono text-[11px] text-text-muted">
        {itemCount} {itemCount === 1 ? "item" : "items"}
      </p>

      <div
        className="absolute top-2 right-2 opacity-0 transition-opacity group-hover:opacity-100"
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
