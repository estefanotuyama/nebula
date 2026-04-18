import { motion } from "framer-motion"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import { SourceBadge } from "./SourceBadge"

interface HeadingBlockProps {
  block: {
    type: "heading"
    level: 1 | 2 | 3 | "1" | "2" | "3"
    text: string
    color?: string | null
    source_slides: number[]
  }
  sectionColor?: NebulaColor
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

export function HeadingBlock({ block, sectionColor }: HeadingBlockProps) {
  const level = String(block.level) as "1" | "2" | "3"
  const style = headingStyles[level]
  const Tag = `h${level}` as "h1" | "h2" | "h3"
  const { ref, isInView } = useBlockInView()
  const showUnderline = (level === "1" || level === "2") && sectionColor
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null

  return (
    <div ref={ref} className={`group ${style.marginTop} mb-2`}>
      <Tag
        className={`${style.size} ${style.fontWeight} ${style.color} m-0`}
      >
        {block.text}
      </Tag>
      {showUnderline && colorClasses && (
        <motion.div
          className={`mt-2 h-0.5 ${colorClasses.bg} rounded-full`}
          style={{
            originX: 0,
            background: `var(--nebula-${sectionColor})`,
            opacity: 0.4,
          }}
          initial={{ scaleX: 0 }}
          animate={isInView ? { scaleX: 1 } : { scaleX: 0 }}
          transition={{ duration: 0.5, ease: "easeOut", delay: 0.2 }}
        />
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}