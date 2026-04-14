import { useState } from "react"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface PredictRevealBlockProps {
  block: {
    type: "predict_reveal"
    question: string
    hint: string | null
    answer: string
    source_slides: number[]
  }
}

export function PredictRevealBlock({ block }: PredictRevealBlockProps) {
  const [revealed, setRevealed] = useState(false)

  return (
    <div className="group my-[18px] rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-4 text-sm font-semibold text-foreground">
        {block.question}
      </p>

      {block.hint && (
        <p className="mb-4 text-[13px] italic text-text-muted">
          {block.hint}
        </p>
      )}

      <button
        type="button"
        onClick={() => setRevealed((prev) => !prev)}
        className="rounded-lg bg-surface-subtle px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-border"
      >
        {revealed ? "Hide Answer" : "Reveal Answer"}
      </button>

      {revealed && (
        <div className="mt-3 rounded-lg border border-border bg-surface-subtle px-4 py-3">
          <p className="text-[13px] leading-relaxed text-text-secondary">
            <InlineMarkdown>{block.answer}</InlineMarkdown>
          </p>
        </div>
      )}

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
