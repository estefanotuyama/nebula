import { useMemo } from "react"
import { motion } from "framer-motion"
import katex from "katex"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import {
  staggerContainerVariants,
  staggerItemVariants,
} from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface FormulaBlockProps {
  block: {
    type: "formula"
    latex: string
    description: string | null
    variables: { symbol: string; meaning: string }[] | null
    source_slides: number[]
  }
}

function renderLatex(latex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(latex, {
      displayMode,
      throwOnError: false,
      strict: false,
    })
  } catch {
    return latex
  }
}

export function FormulaBlock({ block }: FormulaBlockProps) {
  const { ref, isInView } = useBlockInView()

  const formulaHtml = useMemo(
    () => renderLatex(block.latex, true),
    [block.latex],
  )

  return (
    <div ref={ref} className="group my-5">
      <StudyAccentCard accent={getBlockAccent("formula")} padding="22px 24px">
        <div className="text-center">
          <Eyebrow as="span" className="study-accent-label">
            Formula
          </Eyebrow>
          <motion.div
            className="mt-3 py-2 text-fg"
            dangerouslySetInnerHTML={{ __html: formulaHtml }}
            initial={{ opacity: 0, scale: 0.95 }}
            animate={
              isInView ? { opacity: 1, scale: 1 } : { opacity: 0, scale: 0.95 }
            }
            transition={{ duration: 0.45, ease: "easeOut" }}
          />
          {block.description && (
            <motion.p
              className="serif mt-3 italic text-fg-secondary"
              style={{ fontSize: 14, lineHeight: 1.55 }}
              initial={{ opacity: 0 }}
              animate={isInView ? { opacity: 1 } : { opacity: 0 }}
              transition={{ duration: 0.35, delay: 0.2 }}
            >
              {block.description}
            </motion.p>
          )}
          {block.variables && block.variables.length > 0 && (
            <motion.div
              className="mt-4 flex flex-wrap justify-center gap-x-5 gap-y-2"
              variants={staggerContainerVariants}
              initial="hidden"
              animate={isInView ? "visible" : "hidden"}
            >
              {block.variables.map((v, i) => (
                <motion.div
                  key={i}
                  className="flex items-center gap-1.5"
                  variants={staggerItemVariants}
                >
                  <span
                    className="text-fg"
                    dangerouslySetInnerHTML={{
                      __html: renderLatex(v.symbol, false),
                    }}
                  />
                  <span
                    className="mono text-fg-faint"
                    style={{ fontSize: 11.5, letterSpacing: "0.02em" }}
                  >
                    {v.meaning}
                  </span>
                </motion.div>
              ))}
            </motion.div>
          )}
        </div>
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
