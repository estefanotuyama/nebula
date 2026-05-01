import { useRef, useEffect } from "react"
import { ArrowUp } from "lucide-react"
import { cn } from "@/lib/utils"

interface ChatInputProps {
  onSend: (message: string) => void
  isStreaming: boolean
  placeholder?: string
}

export function ChatInput({
  onSend,
  isStreaming,
  placeholder = "Ask anything…",
}: ChatInputProps) {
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
    <div
      className="flex items-end gap-2 px-4 py-3"
      style={{ borderTop: "1px solid rgba(244, 245, 251, 0.10)" }}
    >
      <textarea
        ref={textareaRef}
        rows={1}
        placeholder={placeholder}
        className="serif flex-1 resize-none bg-transparent text-fg italic placeholder:text-fg-muted outline-none"
        style={{ fontSize: 14, fontStyle: "italic" }}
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
            ? "cursor-not-allowed text-fg-muted"
            : "text-fg hover:bg-fg/10",
        )}
        style={
          !isStreaming
            ? { boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.14)" }
            : undefined
        }
      >
        <ArrowUp className="size-4" />
      </button>
    </div>
  )
}
