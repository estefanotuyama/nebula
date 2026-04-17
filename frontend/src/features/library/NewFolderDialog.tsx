import { useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogRoot,
  DialogPopup,
  DialogTitle,
  DialogClose,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { apiFetch, type FolderResponse } from "@/lib/api"

interface NewFolderDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  parentId: string | null
  onCreated: (folder: FolderResponse) => void
}

export function NewFolderDialog({
  open,
  onOpenChange,
  parentId,
  onCreated,
}: NewFolderDialogProps) {
  const [name, setName] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) {
      setName("")
      setError(null)
    }
    onOpenChange(nextOpen)
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim() || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      const folder = await apiFetch<FolderResponse>("/folders", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), parent_id: parentId }),
      })
      onCreated(folder)
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create folder")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={open} onOpenChange={handleOpenChange}>
      <DialogPopup>
        <DialogTitle className="mb-4 text-base font-semibold text-foreground">
          New folder
        </DialogTitle>

        <form onSubmit={handleSubmit}>
          <Input
            autoFocus
            placeholder="Folder name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={isSubmitting}
          />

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
              type="submit"
              disabled={!name.trim() || isSubmitting}
            >
              Create
            </Button>
          </div>
        </form>
      </DialogPopup>
    </DialogRoot>
  )
}
