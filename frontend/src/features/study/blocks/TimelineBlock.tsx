import { useState } from "react"
import { AnimatePresence, motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { timelineStepVariants, timelineConnectorVariants, timelineConnectorVerticalVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"

interface TimelineBlockProps {
  block: {
    type: "timeline"
    title: string | null
    orientation: "horizontal" | "vertical"
    steps: { label: string; description: string; icon: string | null }[]
    source_slides: number[]
  }
}

// v2: brand violet replaces cyan as the active accent so timelines feel
// part of the same family as headings + quiz; resting state is dimmer for
// less visual weight at scale.
export function TimelineBlock({ block }: TimelineBlockProps) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)
  const { ref, isInView } = useBlockInView()

  const isHorizontal = block.orientation === "horizontal"

  return (
    <div ref={ref} className="group my-4">
      {block.title && (
        <h3 className="mb-4 font-editorial text-[22px] font-medium leading-tight tracking-[-0.01em] text-foreground">
          {block.title}
        </h3>
      )}
      <motion.div
        className={`flex ${isHorizontal ? "flex-row items-center" : "flex-col items-start"} gap-0`}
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
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border font-mono text-[12px] font-semibold transition-all hover:scale-105 ${
                  isActive
                    ? "border-nebula-violet bg-nebula-violet text-background ring-4 ring-nebula-violet/20"
                    : isCompleted
                    ? "border-nebula-violet/40 bg-nebula-violet-bg text-nebula-violet"
                    : "border-border-subtle bg-surface text-text-muted hover:border-nebula-violet/40 hover:text-nebula-violet"
                }`}
                variants={timelineStepVariants}
              >
                {idx + 1}
              </motion.button>
              {idx < block.steps.length - 1 && (
                <motion.div
                  className={`${
                    isHorizontal ? "h-px w-10" : "ml-[15px] h-8 w-px"
                  } ${isCompleted ? "bg-nebula-violet/40" : "bg-border-subtle"}`}
                  style={{ originX: 0, originY: 0 }}
                  variants={isHorizontal ? timelineConnectorVariants : timelineConnectorVerticalVariants}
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
            className="mt-4 rounded-xl border border-border-subtle bg-surface p-4"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            <div className="mb-1 flex items-center gap-2">
              <span className="font-mono text-[10.5px] tracking-[0.16em] uppercase text-nebula-violet">
                Step {activeIndex + 1}
              </span>
              <span className="font-semibold text-foreground">
                {block.steps[activeIndex].label}
              </span>
            </div>
            <p className="text-sm leading-relaxed text-text-secondary">
              {block.steps[activeIndex].description}
            </p>
          </motion.div>
        )}
      </AnimatePresence>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
