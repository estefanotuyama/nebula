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

export function TimelineBlock({ block }: TimelineBlockProps) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)
  const { ref, isInView } = useBlockInView()

  const isHorizontal = block.orientation === "horizontal"

  return (
    <div ref={ref} className="group my-4">
      {block.title && (
        <h3 className="mb-3 text-[16px] font-semibold leading-[26px] text-foreground">{block.title}</h3>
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
        {block.steps.map((step, idx) => {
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
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 text-sm font-medium transition-all hover:scale-105 ${
                  isActive
                    ? "border-nebula-cyan bg-nebula-cyan text-background"
                    : isCompleted
                    ? "border-nebula-emerald bg-nebula-emerald/20 text-nebula-emerald"
                    : "border-border bg-surface text-text-muted hover:border-nebula-cyan"
                }`}
                variants={timelineStepVariants}
              >
                {idx + 1}
              </motion.button>
              {idx < block.steps.length - 1 && (
                <motion.div
                  className={`${
                    isHorizontal ? "h-0.5 w-8" : "ml-[15px] h-8 w-0.5"
                  } ${isCompleted ? "bg-nebula-emerald" : "bg-border"}`}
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
            className="mt-4 rounded-lg border border-border bg-surface p-4"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            <div className="mb-1 flex items-center gap-2">
              {block.steps[activeIndex].icon && (
                <span className="text-lg">{block.steps[activeIndex].icon}</span>
              )}
              <span className="font-semibold text-foreground">
                {block.steps[activeIndex].label}
              </span>
            </div>
            <p className="text-sm text-text-secondary">
              {block.steps[activeIndex].description}
            </p>
          </motion.div>
        )}
      </AnimatePresence>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}