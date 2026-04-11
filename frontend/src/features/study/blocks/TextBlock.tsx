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
  const isLead = block.style === "lead"

  return (
    <div className="group mb-0.5">
      <p
        className={`${
          isLead ? "text-[16.5px]" : "text-[15px]"
        } leading-relaxed ${isLead ? "text-text-secondary" : "text-[#777]"} m-0`}
      >
        <InlineMarkdown>{block.content}</InlineMarkdown>
      </p>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}