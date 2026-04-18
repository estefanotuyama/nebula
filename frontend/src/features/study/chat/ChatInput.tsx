import { useRef, useEffect } from "react"
import { ArrowUp } from "lucide-react"
import { cn } from "@/lib/utils"

interface ChatInputProps {
  onSend: (message: string) => void
  isStreaming: boolean
}

export function ChatInput({ onSend, isStreaming }: ChatInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    textareaRef.current?.focus()
  }, [])

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  function submit() {
    const value = textareaRef.current?.value.trim()
    if (!value || isStreaming) return
    onSend(value)
    if (textareaRef.current) {
      textareaRef.current.value = ""
      textareaRef.current.style.height = "auto"
    }
  }

  function handleInput() {
    const el = textareaRef.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
  }

  return (
    <div className="flex items-end gap-2 border-t border-border px-4 py-3">
      <textarea
        ref={textareaRef}
        rows={1}
        placeholder="Ask about this content..."
        className="flex-1 resize-none bg-transparent text-base text-foreground placeholder:text-text-muted outline-none"
        onKeyDown={handleKeyDown}
        onInput={handleInput}
        disabled={isStreaming}
      />
      <button
        onClick={submit}
        disabled={isStreaming}
        className={cn(
          "flex size-7 shrink-0 items-center justify-center rounded-lg transition-colors",
          isStreaming
            ? "cursor-not-allowed text-text-muted"
            : "bg-primary text-primary-foreground hover:bg-primary/80",
        )}
      >
        <ArrowUp className="size-4" />
      </button>
    </div>
  )
}
