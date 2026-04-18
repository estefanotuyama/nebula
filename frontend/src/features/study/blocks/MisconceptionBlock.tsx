import { motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { cascadeContainerVariants, cascadeItemVariants } from "@/features/study/lib/animationVariants"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface MisconceptionBlockProps {
  block: {
    type: "misconception"
    title: string
    wrong: string
    why_wrong: string
    correct: string
    source_slides: number[]
  }
}

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-4 rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-4 text-sm font-semibold text-foreground">
        {block.title}
      </p>

      <motion.div
        className="flex flex-col gap-3"
        variants={cascadeContainerVariants}
        initial="hidden"
        animate={isInView ? "visible" : "hidden"}
      >
        <motion.div className="rounded-lg border-l-2 border-l-nebula-rose bg-nebula-rose-bg p-[14px_18px]" variants={cascadeItemVariants}>
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-rose">
            Common belief
          </p>
          <p className="text-[16px] leading-[26px] text-text-secondary">
            <InlineMarkdown>{block.wrong}</InlineMarkdown>
          </p>
        </motion.div>

        <motion.div className="rounded-lg border-l-2 border-l-nebula-amber bg-nebula-amber-bg p-[14px_18px]" variants={cascadeItemVariants}>
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-amber">
            Why it's wrong
          </p>
          <p className="text-[16px] leading-[26px] text-text-secondary">
            <InlineMarkdown>{block.why_wrong}</InlineMarkdown>
          </p>
        </motion.div>

        <motion.div className="rounded-lg border-l-2 border-l-nebula-emerald bg-nebula-emerald-bg p-[14px_18px]" variants={cascadeItemVariants}>
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-emerald">
            Correct understanding
          </p>
          <p className="text-[16px] leading-[26px] text-text-secondary">
            <InlineMarkdown>{block.correct}</InlineMarkdown>
          </p>
        </motion.div>
      </motion.div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
