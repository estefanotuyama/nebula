import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogRoot,
  DialogPopup,
  DialogTitle,
  DialogClose,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { updateStudy } from "@/lib/api"

interface RenameStudyDialogProps {
  study: { id: string; title: string } | null
  onOpenChange: (open: boolean) => void
  onRenamed: (id: string, newTitle: string) => void
}

export function RenameStudyDialog({
  study,
  onOpenChange,
  onRenamed,
}: RenameStudyDialogProps) {
  const [title, setTitle] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (study) {
      setTitle(study.title)
      setError(null)
    }
  }, [study])

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) setError(null)
    onOpenChange(nextOpen)
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!study || !title.trim() || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      await updateStudy(study.id, { title: title.trim() })
      onRenamed(study.id, title.trim())
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename study")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={study !== null} onOpenChange={handleOpenChange}>
      <DialogPopup
        initialFocus={(interactionType) => {
          if (interactionType !== "keyboard") {
            return inputRef.current ?? false
          }
          return true
        }}
      >
        <DialogTitle className="mb-4 text-base font-semibold text-foreground">
          Rename study
        </DialogTitle>

        <form onSubmit={handleSubmit}>
          <Input
            ref={inputRef}
            placeholder="Study title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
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
            <Button type="submit" disabled={!title.trim() || isSubmitting}>
              Rename
            </Button>
          </div>
        </form>
      </DialogPopup>
    </DialogRoot>
  )
}
