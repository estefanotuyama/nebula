import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface TextBlockProps {
  block: {
    type: "text"
    content: string
    style: "default" | "lead"
    source_slides: number[]
  }
}

export function TextBlock({ block }: TextBlockProps) {
  return (
    <div className="group mt-1 mb-1">
      <p className="text-[16px] leading-[26px] text-text-secondary m-0">
        <InlineMarkdown>{block.content}</InlineMarkdown>
      </p>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}