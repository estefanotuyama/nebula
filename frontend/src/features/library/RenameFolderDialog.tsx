import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogRoot,
  DialogPopup,
  DialogTitle,
  DialogClose,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { apiFetch, type FolderResponse } from "@/lib/api"

interface RenameFolderDialogProps {
  folder: { id: string; name: string } | null
  onOpenChange: (open: boolean) => void
  onRenamed: (id: string, newName: string) => void
}

export function RenameFolderDialog({
  folder,
  onOpenChange,
  onRenamed,
}: RenameFolderDialogProps) {
  const [name, setName] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (folder) {
      setName(folder.name)
      setError(null)
    }
  }, [folder])

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) {
      setError(null)
    }
    onOpenChange(nextOpen)
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!folder || !name.trim() || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      await apiFetch<FolderResponse>(`/folders/${folder.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: name.trim() }),
      })
      onRenamed(folder.id, name.trim())
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename folder")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={folder !== null} onOpenChange={handleOpenChange}>
      <DialogPopup
        initialFocus={(interactionType) => {
          if (interactionType !== "keyboard") {
            return inputRef.current ?? false
          }
          return true
        }}
      >
        <DialogTitle className="mb-4 text-base font-semibold text-foreground">
          Rename folder
        </DialogTitle>

        <form onSubmit={handleSubmit}>
          <Input
            ref={inputRef}
            placeholder="Folder name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            onFocus={(e) => e.target.select()}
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
              Rename
            </Button>
          </div>
        </form>
      </DialogPopup>
    </DialogRoot>
  )
}
