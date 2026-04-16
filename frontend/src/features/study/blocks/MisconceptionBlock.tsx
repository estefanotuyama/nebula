import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface MisconceptionBlockProps {
  block: {
    type: "misconception"
    title: string
    wrong: string
    why_wrong: string
    correct: string
    source_slides: number[]
  }
}

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  return (
    <div className="group my-[22px] rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-4 text-sm font-semibold text-foreground">
        {block.title}
      </p>

      <div className="flex flex-col gap-3">
        <div className="rounded-lg border-l-2 border-l-nebula-red bg-nebula-red-bg p-[14px_18px]">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-red">
            Common belief
          </p>
          <p className="text-[14px] leading-relaxed text-text-secondary">
            <InlineMarkdown>{block.wrong}</InlineMarkdown>
          </p>
        </div>

        <div className="rounded-lg border-l-2 border-l-nebula-amber bg-nebula-amber-bg p-[14px_18px]">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-amber">
            Why it's wrong
          </p>
          <p className="text-[14px] leading-relaxed text-text-secondary">
            <InlineMarkdown>{block.why_wrong}</InlineMarkdown>
          </p>
        </div>

        <div className="rounded-lg border-l-2 border-l-nebula-green bg-nebula-green-bg p-[14px_18px]">
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-green">
            Correct understanding
          </p>
          <p className="text-[14px] leading-relaxed text-text-secondary">
            <InlineMarkdown>{block.correct}</InlineMarkdown>
          </p>
        </div>
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
