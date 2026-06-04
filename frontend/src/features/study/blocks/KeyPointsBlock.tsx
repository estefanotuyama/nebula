import { motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import {
  staggerContainerVariants,
  staggerItemVariants,
} from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface KeyPointsBlockProps {
  block: {
    type: "key_points"
    title: string | null
    items: { text: string; icon: string | null }[]
    source_slides: number[]
  }
}

export function KeyPointsBlock({ block }: KeyPointsBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-5">
      <StudyAccentCard accent={getBlockAccent("key_points")} padding="22px 24px">
        <Eyebrow className="study-accent-label">
          {block.title ?? "Key points"}
        </Eyebrow>
        <motion.ol
          className="m-0 mt-3 flex list-none flex-col gap-3 p-0"
          variants={staggerContainerVariants}
          initial="hidden"
          animate={isInView ? "visible" : "hidden"}
        >
          {block.items.slice(0, 7).map((item, index) => (
            <motion.li
              key={index}
              className="grid grid-cols-[auto_1fr] items-baseline gap-4"
              variants={staggerItemVariants}
            >
              <span
                className="mono tabular-nums text-fg-faint"
                style={{ fontSize: 11, letterSpacing: "0.04em" }}
              >
                {String(index + 1).padStart(2, "0")}
              </span>
              <span
                className="text-fg-secondary"
                style={{ fontSize: 14.5, lineHeight: 1.55 }}
              >
                {item.text}
              </span>
            </motion.li>
          ))}
        </motion.ol>
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
