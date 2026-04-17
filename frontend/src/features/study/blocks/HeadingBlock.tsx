import { SourceBadge } from "./SourceBadge"

interface HeadingBlockProps {
  block: {
    type: "heading"
    level: 1 | 2 | 3 | "1" | "2" | "3"
    text: string
    color?: string | null
    source_slides: number[]
  }
}

const headingStyles: Record<string, { size: string; fontWeight: string; color: string; marginTop: string }> = {
  "1": {
    size: "text-[24px] leading-[32px]",
    fontWeight: "font-semibold",
    color: "text-foreground",
    marginTop: "mt-10",
  },
  "2": {
    size: "text-[20px] leading-[28px]",
    fontWeight: "font-semibold",
    color: "text-foreground",
    marginTop: "mt-8",
  },
  "3": {
    size: "text-[16px] leading-[26px]",
    fontWeight: "font-semibold",
    color: "text-text-secondary",
    marginTop: "mt-6",
  },
}

export function HeadingBlock({ block }: HeadingBlockProps) {
  const level = String(block.level) as "1" | "2" | "3"
  const style = headingStyles[level]
  const Tag = `h${level}` as "h1" | "h2" | "h3"

  return (
    <div className={`group ${style.marginTop} mb-2`}>
      <Tag
        className={`${style.size} ${style.fontWeight} ${style.color} m-0`}
      >
        {block.text}
      </Tag>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}