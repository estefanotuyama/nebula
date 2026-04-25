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

// v2: lead paragraphs render in editorial serif italic for a confident
// opening voice; default paragraphs stay on the sans body face.
export function TextBlock({ block }: TextBlockProps) {
  const isLead = block.style === "lead"

  return (
    <div className="group mt-1 mb-1">
      {isLead ? (
        <p className="m-0 font-editorial text-[19px] italic leading-[1.5] text-text-secondary">
          <InlineMarkdown>{block.content}</InlineMarkdown>
        </p>
      ) : (
        <p className="m-0 text-[16px] leading-[26px] text-text-secondary">
          <InlineMarkdown>{block.content}</InlineMarkdown>
        </p>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
