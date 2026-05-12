import { Eyebrow, NebCard } from "@/components/atmosphere"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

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

const calloutGlow: Record<
  CalloutBlockProps["block"]["variant"],
  string | null
> = {
  definition: null,
  example: null,
  tip: "var(--correct-soft)",
  warning: "var(--warning-soft)",
  info: "var(--info-soft)",
}

export function CalloutBlock({ block }: CalloutBlockProps) {
  const label = calloutLabels[block.variant]
  const glow = calloutGlow[block.variant]

  const glowStyle = glow
    ? {
        boxShadow: `inset 0 1px 0 rgba(255, 255, 255, 0.18), inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 0 40px -8px ${glow}, 0 30px 80px -40px rgba(0, 0, 0, 0.55)`,
      }
    : undefined

  return (
    <div className="group my-5">
      <NebCard padding="20px 22px" style={glowStyle}>
        <div className="mb-2 flex items-baseline gap-3">
          <Eyebrow as="span">{label}</Eyebrow>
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
      </NebCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
