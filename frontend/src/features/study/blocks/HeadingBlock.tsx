import { SourceBadge } from "./SourceBadge"

interface HeadingBlockProps {
  block: {
    type: "heading"
    level: 1 | 2 | 3 | "1" | "2" | "3"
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
  const level = String(block.level) as "1" | "2" | "3"
  const style = headingStyles[level]
  const Tag = `h${level}` as "h1" | "h2" | "h3"

  return (
    <div className={`group ${style.marginTop} mb-1`}>
      <Tag
        className={`${style.size} ${style.fontWeight} ${style.letterSpacing} ${style.color} m-0 leading-tight`}
      >
        {block.text}
      </Tag>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}