import { SourceBadge } from "./SourceBadge"

interface ImageRefBlockProps {
  block: {
    type: "image_ref"
    slide_number: number
    image_index: number
    alt_text: string
    explanation: string
    source_slides: number[]
  }
}

export function ImageRefBlock({ block }: ImageRefBlockProps) {
  return (
    <div className="group my-[18px]">
      <div className="flex items-start gap-4 rounded-[10px] border border-border bg-surface p-[18px]">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-surface-subtle text-text-muted">
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <circle cx="8.5" cy="8.5" r="1.5" />
            <path d="m21 15-5-5L5 21" />
          </svg>
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-foreground">{block.alt_text}</p>
          <p className="mt-1 text-[13px] leading-relaxed text-text-secondary">
            {block.explanation}
          </p>
        </div>
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
