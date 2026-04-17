import { useMemo } from "react"
import { motion } from "framer-motion"
import katex from "katex"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerContainerVariants, staggerItemVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"

interface FormulaBlockProps {
  block: {
    type: "formula"
    latex: string
    description: string | null
    variables: { symbol: string; meaning: string }[] | null
    source_slides: number[]
  }
  sectionColor?: NebulaColor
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

export function FormulaBlock({ block, sectionColor }: FormulaBlockProps) {
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null
  const { ref, isInView } = useBlockInView()

  const formulaHtml = useMemo(
    () => renderLatex(block.latex, true),
    [block.latex],
  )

  return (
    <div ref={ref} className={`group my-4 rounded-lg ${colorClasses ? `border-t-2 ${colorClasses.borderTop}` : "border border-border"} bg-surface p-5 text-center`}>
      <motion.div
        className="py-2 text-foreground"
        dangerouslySetInnerHTML={{ __html: formulaHtml }}
        initial={{ opacity: 0, scale: 0.95 }}
        animate={isInView ? { opacity: 1, scale: 1 } : { opacity: 0, scale: 0.95 }}
        transition={{ duration: 0.45, ease: "easeOut" }}
      />
      {block.description && (
        <motion.p
          className="mt-2 text-[13px] leading-relaxed italic text-text-secondary"
          initial={{ opacity: 0 }}
          animate={isInView ? { opacity: 1 } : { opacity: 0 }}
          transition={{ duration: 0.35, delay: 0.2 }}
        >
          {block.description}
        </motion.p>
      )}
      {block.variables && block.variables.length > 0 && (
        <motion.div
          className="mt-3 flex flex-wrap justify-center gap-x-5 gap-y-2"
          variants={staggerContainerVariants}
          initial="hidden"
          animate={isInView ? "visible" : "hidden"}
        >
          {block.variables.map((v, i) => (
            <motion.div key={i} className="flex items-center gap-1.5" variants={staggerItemVariants}>
              <span
                className="text-foreground"
                dangerouslySetInnerHTML={{ __html: renderLatex(v.symbol, false) }}
              />
              <span className="text-[11.5px] text-text-muted">{v.meaning}</span>
            </motion.div>
          ))}
        </motion.div>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
