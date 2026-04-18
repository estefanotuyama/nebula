import { useState } from "react"
import { AnimatePresence, motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { cascadeContainerVariants, cascadeItemVariants } from "@/features/study/lib/animationVariants"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface WorkedExampleBlockProps {
  block: {
    type: "worked_example"
    title: string
    problem: string
    subgoals: {
      label: string
      steps: { action: string; reasoning: string }[]
    }[]
    takeaway: string
    source_slides: number[]
  }
}

export function WorkedExampleBlock({ block }: WorkedExampleBlockProps) {
  const [openIndices, setOpenIndices] = useState<Set<number>>(
    () => new Set([0]),
  )
  const { ref, isInView } = useBlockInView()

  function toggle(index: number) {
    setOpenIndices((prev) => {
      const next = new Set(prev)
      if (next.has(index)) {
        next.delete(index)
      } else {
        next.add(index)
      }
      return next
    })
  }

  return (
    <div ref={ref} className="group my-4 rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-1 text-sm font-semibold text-foreground">
        {block.title}
      </p>
      <p className="mb-[18px] text-[13px] leading-relaxed text-text-secondary">
        <InlineMarkdown>{block.problem}</InlineMarkdown>
      </p>

      <motion.div
        className="flex flex-col gap-2"
        variants={cascadeContainerVariants}
        initial="hidden"
        animate={isInView ? "visible" : "hidden"}
      >
        {block.subgoals.map((subgoal, idx) => {
          const isOpen = openIndices.has(idx)

          return (
            <motion.div key={idx} variants={cascadeItemVariants}>
              <button
                type="button"
                onClick={() => toggle(idx)}
                className="flex w-full items-center gap-2 rounded-lg bg-surface-subtle px-4 py-2.5 text-left transition-colors hover:bg-border/50"
              >
                <motion.span
                  className="text-xs text-text-muted"
                  animate={{ rotate: isOpen ? 90 : 0 }}
                  transition={{ duration: 0.2 }}
                >
                  {"\u25B6"}
                </motion.span>
                <span className="text-sm font-medium text-foreground">
                  {subgoal.label}
                </span>
              </button>

              <AnimatePresence initial={false}>
                {isOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.25, ease: "easeOut" }}
                    className="overflow-hidden"
                  >
                    <div className="ml-4 mt-2 flex flex-col gap-2 border-l border-border pl-4">
                      {subgoal.steps.map((step, stepIdx) => (
                        <div key={stepIdx}>
                          <p className="text-[13px] font-medium text-foreground">
                            {step.action}
                          </p>
                          <p className="mt-0.5 text-[13px] italic text-text-muted">
                            {step.reasoning}
                          </p>
                        </div>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.div>
          )
        })}
      </motion.div>

      <motion.div
        className="mt-4 rounded-lg border-l-2 border-l-nebula-emerald bg-nebula-emerald-bg p-[14px_18px]"
        initial={{ opacity: 0, y: 8 }}
        animate={isInView ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
        transition={{ duration: 0.35, delay: block.subgoals.length * 0.15 + 0.3 }}
      >
        <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-emerald">
          Takeaway
        </p>
        <p className="text-[13px] leading-relaxed text-text-secondary">
          <InlineMarkdown>{block.takeaway}</InlineMarkdown>
        </p>
      </motion.div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
