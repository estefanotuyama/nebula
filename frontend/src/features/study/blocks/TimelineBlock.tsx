import { useState } from "react"
import { SourceBadge } from "./SourceBadge"

interface TimelineBlockProps {
  block: {
    type: "timeline"
    title: string | null
    orientation: "horizontal" | "vertical"
    steps: { label: string; description: string; icon: string | null }[]
    source_slides: number[]
  }
}

export function TimelineBlock({ block }: TimelineBlockProps) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)

  const isHorizontal = block.orientation === "horizontal"

  return (
    <div className="group my-4">
      {block.title && (
        <h3 className="mb-3 text-[16px] font-semibold leading-[26px] text-foreground">{block.title}</h3>
      )}
      <div
        className={`flex ${isHorizontal ? "flex-row items-center" : "flex-col items-start"} gap-0`}
      >
        {block.steps.map((step, idx) => {
          const isActive = activeIndex === idx
          const isCompleted = activeIndex !== null && idx < activeIndex

          return (
            <div
              key={idx}
              className={`flex ${isHorizontal ? "flex-row" : "flex-col"} items-center`}
            >
              <button
                type="button"
                onClick={() => setActiveIndex(isActive ? null : idx)}
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 text-sm font-medium transition-all hover:scale-105 ${
                  isActive
                    ? "border-nebula-cyan bg-nebula-cyan text-background"
                    : isCompleted
                    ? "border-nebula-green bg-nebula-green/20 text-nebula-green"
                    : "border-border bg-surface text-text-muted hover:border-nebula-cyan"
                }`}
              >
                {idx + 1}
              </button>
              {idx < block.steps.length - 1 && (
                <div
                  className={`${
                    isHorizontal ? "h-0.5 w-8" : "ml-[15px] h-8 w-0.5"
                  } ${isCompleted ? "bg-nebula-green" : "bg-border"}`}
                />
              )}
            </div>
          )
        })}
      </div>

      {activeIndex !== null && block.steps[activeIndex] && (
        <div className="mt-4 rounded-lg border border-border bg-surface p-4">
          <div className="mb-1 flex items-center gap-2">
            {block.steps[activeIndex].icon && (
              <span className="text-lg">{block.steps[activeIndex].icon}</span>
            )}
            <span className="font-semibold text-foreground">
              {block.steps[activeIndex].label}
            </span>
          </div>
          <p className="text-sm text-text-secondary">
            {block.steps[activeIndex].description}
          </p>
        </div>
      )}

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}