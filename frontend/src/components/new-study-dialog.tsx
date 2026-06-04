import { FileText, Lightbulb } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import {
  DialogDescription,
  DialogPopup,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"
import { cn } from "@/lib/utils"

interface NewStudyDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  folderId: string | null
  folderPath: BreadcrumbSegment[]
}

function buildPath(path: "/upload" | "/learn", folderId: string | null) {
  if (!folderId) return path
  return `${path}?folder_id=${folderId}`
}

function OptionCard({
  to,
  state,
  icon,
  title,
  description,
  className,
}: {
  to: string
  state: { folderPath: BreadcrumbSegment[] }
  icon: ReactNode
  title: string
  description: string
  className?: string
}) {
  return (
    <Link
      to={to}
      state={state}
      className={cn(
        "group flex min-h-36 flex-col justify-between rounded-xl border border-edge bg-surface px-4 py-4 text-left transition-colors outline-none hover:border-edge-strong hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-brand-line",
        className,
      )}
    >
      <span className="flex size-9 items-center justify-center rounded-lg bg-bg-elev text-fg">
        {icon}
      </span>
      <span>
        <span className="block text-sm font-medium text-fg">{title}</span>
        <span className="mt-1 block text-[0.8125rem] leading-5 text-fg-muted">
          {description}
        </span>
      </span>
    </Link>
  )
}

export function NewStudyDialog({
  open,
  onOpenChange,
  folderId,
  folderPath,
}: NewStudyDialogProps) {
  const state = { folderPath }

  return (
    <DialogRoot open={open} onOpenChange={onOpenChange}>
      <DialogPopup className="w-[min(92vw,34rem)]">
        <DialogTitle className="text-base font-semibold text-fg">
          New study
        </DialogTitle>
        <DialogDescription className="mt-1 text-[0.8125rem] text-fg-muted">
          Choose how you want to start.
        </DialogDescription>

        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <OptionCard
            to={buildPath("/upload", folderId)}
            state={state}
            icon={<FileText className="size-4" aria-hidden />}
            title="From slides"
            description="Upload a .pptx or .pdf"
          />
          <OptionCard
            to={buildPath("/learn", folderId)}
            state={state}
            icon={<Lightbulb className="size-4" aria-hidden />}
            title="Learn anything"
            description="Chat to describe a topic"
          />
        </div>
      </DialogPopup>
    </DialogRoot>
  )
}
