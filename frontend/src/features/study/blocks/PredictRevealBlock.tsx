import { useState } from "react"
import { motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface PredictRevealBlockProps {
  block: {
    type: "predict_reveal"
    question: string
    hint: string | null
    answer: string
    source_slides: number[]
  }
}

export function PredictRevealBlock({ block }: PredictRevealBlockProps) {
  const [revealed, setRevealed] = useState(false)

  return (
    <div className="group my-5">
      <StudyAccentCard accent={getBlockAccent("predict_reveal")} padding="22px 24px">
        <Eyebrow className="study-accent-label">Predict & reveal</Eyebrow>
        <p
          className="serif mt-3 mb-4 text-fg"
          style={{ fontSize: 17, fontWeight: 500, lineHeight: 1.4 }}
        >
          {block.question}
        </p>

        {block.hint && (
          <p
            className="serif mb-4 italic text-fg-muted"
            style={{ fontSize: 14, lineHeight: 1.55 }}
          >
            {block.hint}
          </p>
        )}

        <button
          type="button"
          onClick={() => setRevealed((prev) => !prev)}
          className="rounded-full px-4 py-1.5 text-fg transition-colors hover:bg-fg/10"
          style={{
            fontSize: 13,
            boxShadow: "inset 0 0 0 1px var(--edge-strong)",
          }}
        >
          {revealed ? "Hide Answer" : "Reveal Answer"}
        </button>

        {revealed && (
          <motion.div
            className="mt-4 rounded-md px-4 py-3"
            style={{
              background: "var(--bg-elev)",
              boxShadow: "inset 0 0 0 1px var(--edge-faint)",
            }}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: "easeOut" }}
          >
            <p
              className="text-fg-secondary"
              style={{ fontSize: 14, lineHeight: 1.6 }}
            >
              <InlineMarkdown>{block.answer}</InlineMarkdown>
            </p>
          </motion.div>
        )}
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
