import { useState } from "react"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface WorkedExampleBlockProps {
  block: {
    type: "worked_example"
    title: string
    problem: string
    subgoals: {
      label: string
      steps: { action: string; reasoning: string }[]
    }[]
    takeaway: string
    source_slides: number[]
  }
}

export function WorkedExampleBlock({ block }: WorkedExampleBlockProps) {
  const [openIndices, setOpenIndices] = useState<Set<number>>(
    () => new Set([0]),
  )

  function toggle(index: number) {
    setOpenIndices((prev) => {
      const next = new Set(prev)
      if (next.has(index)) {
        next.delete(index)
      } else {
        next.add(index)
      }
      return next
    })
  }

  return (
    <div className="group my-[26px] rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-1 text-sm font-semibold text-foreground">
        {block.title}
      </p>
      <p className="mb-[18px] text-[13px] leading-relaxed text-text-secondary">
        <InlineMarkdown>{block.problem}</InlineMarkdown>
      </p>

      <div className="flex flex-col gap-2">
        {block.subgoals.map((subgoal, idx) => {
          const isOpen = openIndices.has(idx)

          return (
            <div key={idx}>
              <button
                type="button"
                onClick={() => toggle(idx)}
                className="flex w-full items-center gap-2 rounded-lg bg-surface-subtle px-4 py-2.5 text-left transition-colors hover:bg-border/50"
              >
                <span
                  className={`text-xs text-text-muted transition-transform ${isOpen ? "rotate-90" : ""}`}
                >
                  {"\u25B6"}
                </span>
                <span className="text-sm font-medium text-foreground">
                  {subgoal.label}
                </span>
              </button>

              {isOpen && (
                <div className="ml-4 mt-2 flex flex-col gap-2 border-l border-border pl-4">
                  {subgoal.steps.map((step, stepIdx) => (
                    <div key={stepIdx}>
                      <p className="text-[13px] font-medium text-foreground">
                        {step.action}
                      </p>
                      <p className="mt-0.5 text-[13px] italic text-text-muted">
                        {step.reasoning}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>

      <div className="mt-4 rounded-lg border-l-2 border-l-nebula-green bg-nebula-green-bg p-[14px_18px]">
        <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-green">
          Takeaway
        </p>
        <p className="text-[13px] leading-relaxed text-text-secondary">
          <InlineMarkdown>{block.takeaway}</InlineMarkdown>
        </p>
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
