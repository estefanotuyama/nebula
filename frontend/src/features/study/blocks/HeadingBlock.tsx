import { Eyebrow } from "@/components/atmosphere"
import { SourceBadge } from "./SourceBadge"

interface HeadingBlockProps {
  block: {
    type: "heading"
    level: 1 | 2 | 3 | "1" | "2" | "3"
    text: string
    color?: string | null
    source_slides: number[]
  }
  blockIndex?: number
}

const headingStyles: Record<
  string,
  {
    fontSize: number
    lineHeight: number
    letterSpacing: string
    fontWeight: number
    marginTop: string
  }
> = {
  "1": {
    fontSize: 36,
    lineHeight: 1.12,
    letterSpacing: "-0.025em",
    fontWeight: 400,
    marginTop: "mt-12",
  },
  "2": {
    fontSize: 26,
    lineHeight: 1.22,
    letterSpacing: "-0.020em",
    fontWeight: 400,
    marginTop: "mt-10",
  },
  "3": {
    fontSize: 18,
    lineHeight: 1.4,
    letterSpacing: "-0.015em",
    fontWeight: 500,
    marginTop: "mt-6",
  },
}

function pad2(n: number) {
  return n.toString().padStart(2, "0")
}

export function HeadingBlock({ block, blockIndex }: HeadingBlockProps) {
  const level = String(block.level) as "1" | "2" | "3"
  const style = headingStyles[level]
  const Tag = `h${level}` as "h1" | "h2" | "h3"
  const showSection = level === "2" && typeof blockIndex === "number"

  return (
    <div className={`group ${style.marginTop} mb-3`}>
      {showSection && (
        <Eyebrow className="mb-2">§ {pad2((blockIndex ?? 0) + 1)}</Eyebrow>
      )}
      <Tag
        className="serif m-0 text-fg"
        style={{
          fontSize: style.fontSize,
          lineHeight: style.lineHeight,
          letterSpacing: style.letterSpacing,
          fontWeight: style.fontWeight,
        }}
      >
        {block.text}
      </Tag>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
