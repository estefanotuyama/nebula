import { useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogClose,
  DialogPopup,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"

interface DeleteChatDialogProps {
  session: { id: string; title: string } | null
  onOpenChange: (open: boolean) => void
  onDeleted: (id: string) => Promise<void> | void
}

export function DeleteChatDialog({
  session,
  onOpenChange,
  onDeleted,
}: DeleteChatDialogProps) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) setError(null)
    onOpenChange(nextOpen)
  }

  async function handleConfirm() {
    if (!session || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      await onDeleted(session.id)
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete chat")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={session !== null} onOpenChange={handleOpenChange}>
      <DialogPopup>
        <DialogTitle className="mb-2 text-base font-semibold text-foreground">
          Delete chat
        </DialogTitle>

        <p className="text-sm text-text-secondary">
          Are you sure you want to delete{" "}
          <span className="font-semibold text-foreground">{session?.title}</span>?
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
