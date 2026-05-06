import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  DialogClose,
  DialogPopup,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"

interface RenameChatDialogProps {
  session: { id: string; title: string } | null
  onOpenChange: (open: boolean) => void
  onRenamed: (id: string, title: string) => Promise<void> | void
}

export function RenameChatDialog({
  session,
  onOpenChange,
  onRenamed,
}: RenameChatDialogProps) {
  const [title, setTitle] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (session) {
      setTitle(session.title)
      setError(null)
    }
  }, [session])

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen) setError(null)
    onOpenChange(nextOpen)
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()
    if (!session || !title.trim() || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      await onRenamed(session.id, title.trim())
      handleOpenChange(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename chat")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <DialogRoot open={session !== null} onOpenChange={handleOpenChange}>
      <DialogPopup
        initialFocus={(interactionType) => {
          if (interactionType !== "keyboard") {
            return inputRef.current ?? false
          }
          return true
        }}
      >
        <DialogTitle className="mb-4 text-base font-semibold text-foreground">
          Rename chat
        </DialogTitle>

        <form onSubmit={handleSubmit}>
          <Input
            ref={inputRef}
            placeholder="Chat title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            onFocus={(event) => event.target.select()}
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
