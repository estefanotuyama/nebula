import { motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import {
  cascadeContainerVariants,
  cascadeItemVariants,
} from "@/features/study/lib/animationVariants"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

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

const sectionLabels = [
  "Common belief",
  "Why it's wrong",
  "Correct understanding",
] as const

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  const { ref, isInView } = useBlockInView()

  const parts = [
    { label: sectionLabels[0], content: block.wrong },
    { label: sectionLabels[1], content: block.why_wrong },
    { label: sectionLabels[2], content: block.correct },
  ]

  return (
    <div ref={ref} className="group my-5">
      <StudyAccentCard accent={getBlockAccent("misconception")} padding="22px 24px">
        <Eyebrow className="study-accent-label">
          Common misconception
        </Eyebrow>
        <p
          className="serif mt-2 mb-4 text-fg"
          style={{ fontSize: 17, fontWeight: 500, lineHeight: 1.35 }}
        >
          {block.title}
        </p>

        <motion.div
          className="flex flex-col gap-4"
          variants={cascadeContainerVariants}
          initial="hidden"
          animate={isInView ? "visible" : "hidden"}
        >
          {parts.map((part) => (
            <motion.div key={part.label} variants={cascadeItemVariants}>
              <Eyebrow as="span">{part.label}</Eyebrow>
              <p
                className="mt-1.5 text-fg-secondary"
                style={{ fontSize: 14.5, lineHeight: 1.6 }}
              >
                <InlineMarkdown>{part.content}</InlineMarkdown>
              </p>
            </motion.div>
          ))}
        </motion.div>
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
