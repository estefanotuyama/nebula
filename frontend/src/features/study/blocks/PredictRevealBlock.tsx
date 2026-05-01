import { useState } from "react"
import { motion } from "framer-motion"
import { Eyebrow, NebCard } from "@/components/atmosphere"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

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
      <NebCard padding="22px 24px">
        <Eyebrow>Predict & reveal</Eyebrow>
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
            boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
          }}
        >
          {revealed ? "Hide Answer" : "Reveal Answer"}
        </button>

        {revealed && (
          <motion.div
            className="mt-4 rounded-md px-4 py-3"
            style={{
              background: "rgba(244, 245, 251, 0.03)",
              boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.06)",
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
      </NebCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
