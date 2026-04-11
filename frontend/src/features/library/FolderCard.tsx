import { Folder } from "lucide-react"

interface FolderCardProps {
  name: string
  itemCount: number
  onClick: () => void
}

export function FolderCard({ name, itemCount, onClick }: FolderCardProps) {
  return (
    <div
      onClick={onClick}
      className="flex min-h-[110px] cursor-pointer flex-col justify-between rounded-xl border border-border bg-surface p-5 transition-all hover:bg-surface-hover"
    >
      <div>
        <Folder className="mb-2.5 size-5 text-text-muted opacity-50" />
        <p className="text-[15px] font-semibold text-foreground">{name}</p>
      </div>
      <p className="mt-2 font-mono text-[11px] text-text-muted">
        {itemCount} {itemCount === 1 ? "item" : "items"}
      </p>
    </div>
  )
}
