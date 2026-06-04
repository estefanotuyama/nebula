import { Eyebrow } from "@/components/atmosphere"
import { getCalloutAccent } from "@/features/study/lib/cardAccents"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface CalloutBlockProps {
  block: {
    type: "callout"
    variant: "definition" | "example" | "tip" | "warning" | "info"
    title: string | null
    content: string
    source_slides: number[]
  }
}

const calloutLabels: Record<CalloutBlockProps["block"]["variant"], string> = {
  definition: "Definition",
  example: "Example",
  tip: "Tip",
  warning: "Watch out",
  info: "Note",
}

export function CalloutBlock({ block }: CalloutBlockProps) {
  const label = calloutLabels[block.variant]
  const accent = getCalloutAccent(block.variant)

  return (
    <div className="group my-5">
      <StudyAccentCard accent={accent} padding="20px 22px">
        <div className="mb-2 flex items-baseline gap-3">
          <Eyebrow as="span" className="study-accent-label">
            {label}
          </Eyebrow>
          {block.title && (
            <span
              className="serif text-fg"
              style={{ fontSize: 15, fontWeight: 500 }}
            >
              {block.title}
            </span>
          )}
        </div>
        <p
          className="m-0 text-fg-secondary"
          style={{ fontSize: 15.5, lineHeight: 1.65 }}
        >
          <InlineMarkdown>{block.content}</InlineMarkdown>
        </p>
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
