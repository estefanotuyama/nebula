import { useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogRoot,
  DialogPopup,
  DialogTitle,
  DialogClose,
} from "@/components/ui/dialog"
import { apiFetch } from "@/lib/api"

interface DeleteFolderDialogProps {
  folder: { id: string; name: string } | null
  onOpenChange: (open: boolean) => void
  onDeleted: (id: string) => void
}

export function DeleteFolderDialog({
  folder,
  onOpenChange,
  onDeleted,
}: DeleteFolderDialogProps) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) {
      setError(null)
    }
    onOpenChange(nextOpen)
  }

  async function handleConfirm() {
    if (!folder || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      await apiFetch(`/folders/${folder.id}`, { method: "DELETE" })
      onDeleted(folder.id)
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete folder")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={folder !== null} onOpenChange={handleOpenChange}>
      <DialogPopup>
        <DialogTitle className="mb-2 text-base font-semibold text-foreground">
          Delete folder
        </DialogTitle>

        <p className="text-sm text-text-secondary">
          Are you sure you want to delete{" "}
          <span className="font-semibold text-foreground">{folder?.name}</span>?
          This action cannot be undone.
        </p>

        {error && (
          <p className="mt-2 text-[13px] text-nebula-rose">{error}</p>
        )}

        <div className="mt-4 flex justify-end gap-2">
          <DialogClose
            render={
              <Button type="button" variant="outline" disabled={isSubmitting}>
                Cancel
              </Button>
            }
          />
          <Button
            variant="destructive"
            onClick={handleConfirm}
            disabled={isSubmitting}
          >
            Delete
          </Button>
        </div>
      </DialogPopup>
    </DialogRoot>
  )
}
