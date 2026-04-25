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

// v2: study titles use the editorial serif and are tighter / more bookish.
// h3 stays on system sans because it's often used for sub-sub-section labels
// where typographic punch would be noisy.
const headingStyles: Record<string, { size: string; family: string; fontWeight: string; tracking: string; color: string; marginTop: string }> = {
  "1": {
    size: "text-[34px] leading-[1.15]",
    family: "font-editorial",
    fontWeight: "font-normal",
    tracking: "tracking-[-0.02em]",
    color: "text-foreground",
    marginTop: "mt-10",
  },
  "2": {
    size: "text-[24px] leading-[1.25]",
    family: "font-editorial",
    fontWeight: "font-medium",
    tracking: "tracking-[-0.015em]",
    color: "text-foreground",
    marginTop: "mt-8",
  },
  "3": {
    size: "text-[16px] leading-[26px]",
    family: "font-sans",
    fontWeight: "font-semibold",
    tracking: "tracking-tight",
    color: "text-text-secondary",
    marginTop: "mt-6",
  },
}

const sectionDotClass: Record<NebulaColor, string> = {
  emerald: "bg-nebula-emerald",
  amber: "bg-nebula-amber",
  rose: "bg-nebula-rose",
  cyan: "bg-nebula-cyan",
  violet: "bg-nebula-violet",
  slate: "bg-nebula-slate",
}

export function HeadingBlock({ block, sectionColor }: HeadingBlockProps) {
  const level = String(block.level) as "1" | "2" | "3"
  const style = headingStyles[level]
  const Tag = `h${level}` as "h1" | "h2" | "h3"
  const { ref, isInView } = useBlockInView()
  const showEyebrow = (level === "1" || level === "2") && sectionColor
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null

  return (
    <div ref={ref} className={`group ${style.marginTop} mb-3`}>
      {showEyebrow && colorClasses && (
        <motion.div
          className="mb-2 flex items-center gap-2.5"
          initial={{ opacity: 0 }}
          animate={isInView ? { opacity: 1 } : { opacity: 0 }}
          transition={{ duration: 0.4 }}
        >
          <span className={`h-1.5 w-1.5 rounded-sm ${sectionDotClass[sectionColor]}`} />
          <span className={`text-[10.5px] font-semibold uppercase tracking-[0.16em] ${colorClasses.text}`}>
            {sectionColor}
          </span>
          <motion.span
            className="h-px flex-1 bg-border-subtle"
            initial={{ scaleX: 0 }}
            animate={isInView ? { scaleX: 1 } : { scaleX: 0 }}
            style={{ originX: 0 }}
            transition={{ duration: 0.5, ease: "easeOut", delay: 0.15 }}
          />
        </motion.div>
      )}
      <Tag
        className={`${style.size} ${style.family} ${style.fontWeight} ${style.tracking} ${style.color} m-0`}
      >
        {block.text}
      </Tag>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
