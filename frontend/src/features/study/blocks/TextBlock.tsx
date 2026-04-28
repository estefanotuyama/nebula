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
    <div className="group mt-1 mb-1">
      {isLead ? (
        <p
          className="serif m-0 italic text-fg-secondary"
          style={{ fontSize: 18, lineHeight: 1.55 }}
        >
          <InlineMarkdown>{block.content}</InlineMarkdown>
        </p>
      ) : (
        <p
          className="m-0 text-fg-secondary"
          style={{ fontSize: 16, lineHeight: 1.75 }}
        >
          <InlineMarkdown>{block.content}</InlineMarkdown>
        </p>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
