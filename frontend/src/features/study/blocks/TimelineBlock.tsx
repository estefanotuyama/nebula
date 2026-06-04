import { useState } from "react"
import { AnimatePresence, motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import {
  sectionColorToStudyAccent,
  type StudyCardAccent,
} from "@/features/study/lib/cardAccents"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import {
  timelineStepVariants,
  timelineConnectorVariants,
  timelineConnectorVerticalVariants,
} from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface TimelineBlockProps {
  block: {
    type: "timeline"
    title: string | null
    orientation: "horizontal" | "vertical"
    steps: { label: string; description: string; icon: string | null }[]
    source_slides: number[]
  }
  sectionColor?: NebulaColor
}

export function TimelineBlock({ block, sectionColor }: TimelineBlockProps) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)
  const { ref, isInView } = useBlockInView()

  const isHorizontal = block.orientation === "horizontal"
  const detailAccent: StudyCardAccent =
    sectionColorToStudyAccent(sectionColor) ?? "periwinkle"

  return (
    <div ref={ref} className="group my-5">
      {block.title && (
        <h3
          className="serif mb-4 text-fg"
          style={{
            fontSize: 22,
            fontWeight: 500,
            lineHeight: 1.25,
            letterSpacing: "-0.015em",
          }}
        >
          {block.title}
        </h3>
      )}
      <motion.div
        className={`flex ${isHorizontal ? "flex-row items-center overflow-x-auto" : "flex-col items-start"} gap-0`}
        initial="hidden"
        animate={isInView ? "visible" : "hidden"}
        variants={{
          hidden: {},
          visible: {
            transition: { staggerChildren: 0.12 },
          },
        }}
      >
        {block.steps.map((_, idx) => {
          const isActive = activeIndex === idx
          const isCompleted = activeIndex !== null && idx < activeIndex

          const dotShadow = isActive
            ? "0 0 0 4px var(--nebula-accent-soft), 0 0 16px 0 var(--nebula-accent-glow)"
            : isCompleted
              ? "inset 0 0 0 1px var(--edge-strong)"
              : "inset 0 0 0 1px var(--edge)"

          const dotBg = isActive
            ? "var(--nebula-accent)"
            : isCompleted
              ? "var(--surface-3)"
              : "var(--surface)"

          const dotColor = isActive
            ? "var(--bg)"
            : isCompleted
              ? "var(--fg)"
              : "var(--fg-faint)"

          return (
            <motion.div
              key={idx}
              className={`flex ${isHorizontal ? "flex-row" : "flex-col"} items-center`}
              variants={{
                hidden: {},
                visible: {
                  transition: { staggerChildren: 0.08 },
                },
              }}
            >
              <motion.button
                type="button"
                onClick={() => setActiveIndex(isActive ? null : idx)}
                className="mono flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition-all hover:scale-105"
                style={{
                  fontSize: 12,
                  fontWeight: 500,
                  background: dotBg,
                  color: dotColor,
                  boxShadow: dotShadow,
                }}
                variants={timelineStepVariants}
              >
                {idx + 1}
              </motion.button>
              {idx < block.steps.length - 1 && (
                <motion.div
                  className={isHorizontal ? "h-px w-10" : "ml-[15px] h-8 w-px"}
                  style={{
                    originX: 0,
                    originY: 0,
                    background: isCompleted
                      ? "var(--nebula-accent)"
                      : "var(--edge)",
                  }}
                  variants={
                    isHorizontal
                      ? timelineConnectorVariants
                      : timelineConnectorVerticalVariants
                  }
                />
              )}
            </motion.div>
          )
        })}
      </motion.div>

      <AnimatePresence mode="wait">
        {activeIndex !== null && block.steps[activeIndex] && (
          <motion.div
            key={activeIndex}
            className="mt-4"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            <StudyAccentCard accent={detailAccent} padding="14px 18px">
              <div className="mb-1 flex items-baseline gap-3">
                <Eyebrow as="span" className="study-accent-label">
                  Step {activeIndex + 1}
                </Eyebrow>
                <span
                  className="serif text-fg"
                  style={{ fontSize: 14.5, fontWeight: 500 }}
                >
                  {block.steps[activeIndex].label}
                </span>
              </div>
              <p
                className="text-fg-secondary"
                style={{ fontSize: 14, lineHeight: 1.6 }}
              >
                {block.steps[activeIndex].description}
              </p>
            </StudyAccentCard>
          </motion.div>
        )}
      </AnimatePresence>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
