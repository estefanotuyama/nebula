import { useState } from "react"
import { AnimatePresence, motion } from "framer-motion"
import { Eyebrow, NebCard } from "@/components/atmosphere"
import { useBlockInView } from "@/features/study/useBlockInView"
import {
  cascadeContainerVariants,
  cascadeItemVariants,
} from "@/features/study/lib/animationVariants"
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
    <div ref={ref} className="group my-5">
      <NebCard padding="22px 24px">
        <Eyebrow>Worked example</Eyebrow>
        <p
          className="serif mt-2 text-fg"
          style={{ fontSize: 17, fontWeight: 500, lineHeight: 1.35 }}
        >
          {block.title}
        </p>
        <p
          className="mt-1.5 mb-5 text-fg-secondary"
          style={{ fontSize: 14, lineHeight: 1.6 }}
        >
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
                  className="flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left transition-colors hover:bg-fg/5"
                  style={{
                    background: "rgba(244, 245, 251, 0.03)",
                    boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.06)",
                  }}
                >
                  <span
                    className="mono tabular-nums text-fg-faint"
                    style={{ fontSize: 11, letterSpacing: "0.04em" }}
                  >
                    {String(idx + 1).padStart(2, "0")}
                  </span>
                  <span
                    className="serif flex-1 text-fg"
                    style={{ fontSize: 14.5, fontWeight: 500 }}
                  >
                    {subgoal.label}
                  </span>
                  <motion.span
                    className="mono text-fg-faint"
                    style={{ fontSize: 11 }}
                    animate={{ rotate: isOpen ? 90 : 0 }}
                    transition={{ duration: 0.2 }}
                  >
                    {"\u25B6"}
                  </motion.span>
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
                      <div
                        className="ml-3 mt-2 flex flex-col gap-3 pl-4"
                        style={{
                          borderLeft: "1px solid rgba(244, 245, 251, 0.08)",
                        }}
                      >
                        {subgoal.steps.map((step, stepIdx) => (
                          <div key={stepIdx}>
                            <p
                              className="text-fg"
                              style={{
                                fontSize: 13.5,
                                lineHeight: 1.55,
                                fontWeight: 500,
                              }}
                            >
                              {step.action}
                            </p>
                            <p
                              className="serif mt-1 italic text-fg-muted"
                              style={{ fontSize: 13.5, lineHeight: 1.55 }}
                            >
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
          className="mt-5 rounded-md px-4 py-3"
          style={{
            background: "rgba(244, 245, 251, 0.03)",
            boxShadow:
              "inset 0 0 0 1px rgba(244, 245, 251, 0.06), 0 0 30px -10px var(--correct-soft)",
          }}
          initial={{ opacity: 0, y: 8 }}
          animate={isInView ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
          transition={{
            duration: 0.35,
            delay: block.subgoals.length * 0.15 + 0.3,
          }}
        >
          <Eyebrow as="span" style={{ color: "var(--correct)" }}>
            Takeaway
          </Eyebrow>
          <p
            className="mt-1.5 text-fg-secondary"
            style={{ fontSize: 14, lineHeight: 1.6 }}
          >
            <InlineMarkdown>{block.takeaway}</InlineMarkdown>
          </p>
        </motion.div>
      </NebCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
