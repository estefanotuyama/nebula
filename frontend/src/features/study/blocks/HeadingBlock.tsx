import { SourceBadge } from "./SourceBadge"

interface HeadingBlockProps {
  block: {
    type: "heading"
    level: "1" | "2" | "3"
    text: string
    source_slides: number[]
  }
}

const headingStyles: Record<string, { size: string; fontWeight: string; letterSpacing: string; color: string; marginTop: string }> = {
  "1": {
    size: "text-[28px]",
    fontWeight: "font-bold",
    letterSpacing: "tracking-[-0.03em]",
    color: "text-foreground",
    marginTop: "mt-[52px]",
  },
  "2": {
    size: "text-[20px]",
    fontWeight: "font-semibold",
    letterSpacing: "tracking-[-0.02em]",
    color: "text-foreground",
    marginTop: "mt-[44px]",
  },
  "3": {
    size: "text-[16px]",
    fontWeight: "font-semibold",
    letterSpacing: "tracking-[-0.01em]",
    color: "text-text-secondary",
    marginTop: "mt-[32px]",
  },
}

export function HeadingBlock({ block }: HeadingBlockProps) {
  const style = headingStyles[block.level]

  return (
    <div className={`group ${style.marginTop} mb-1`}>
      <h2
        className={`${style.size} ${style.fontWeight} ${style.letterSpacing} ${style.color} m-0 leading-tight`}
      >
        {block.text}
      </h2>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}