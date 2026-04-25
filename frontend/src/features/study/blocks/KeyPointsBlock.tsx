import { motion } from "framer-motion"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerContainerVariants, staggerItemVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"

interface KeyPointsBlockProps {
  block: {
    type: "key_points"
    title: string | null
    items: { text: string; icon: string | null }[]
    source_slides: number[]
  }
  sectionColor?: NebulaColor
}

// v2: numbered list (01, 02, \u2026) instead of icon glyphs \u2014 reads as a tight
// editorial enumeration. Section colour stays as the eyebrow accent.
export function KeyPointsBlock({ block, sectionColor }: KeyPointsBlockProps) {
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null
  const { ref, isInView } = useBlockInView()

  return (
    <div
      ref={ref}
      className="group my-4 rounded-xl border border-border-subtle bg-surface px-6 py-5"
    >
      {block.title && (
        <p
          className={`m-0 mb-4 text-[11px] font-bold uppercase tracking-[0.16em] ${colorClasses ? colorClasses.text : "text-nebula-violet"}`}
        >
          {block.title}
        </p>
      )}
      <motion.ol
        className="m-0 flex list-none flex-col gap-2.5 p-0"
        variants={staggerContainerVariants}
        initial="hidden"
        animate={isInView ? "visible" : "hidden"}
      >
        {block.items.slice(0, 7).map((item, index) => (
          <motion.li
            key={index}
            className="grid grid-cols-[auto_1fr] items-baseline gap-3.5"
            variants={staggerItemVariants}
          >
            <span className="font-mono text-[11px] tracking-wider text-text-muted tabular-nums">
              {String(index + 1).padStart(2, "0")}
            </span>
            <span className="text-[14.5px] leading-[1.55] text-text-secondary">
              {item.text}
            </span>
          </motion.li>
        ))}
      </motion.ol>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
