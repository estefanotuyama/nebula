import { motion } from "framer-motion"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import { SourceBadge } from "./SourceBadge"
import { useHighlightedCode } from "./useHighlightedCode"

interface CodeBlockProps {
  block: {
    type: "code"
    language: string
    code: string
    title: string | null
    explanation: string | null
    source_slides: number[]
  }
  sectionColor?: NebulaColor
}

export function CodeBlock({ block, sectionColor }: CodeBlockProps) {
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null
  const highlightedHtml = useHighlightedCode(block.code, block.language)
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-4">
      {block.title && (
        <p className="mb-1.5 text-[13px] font-semibold text-text-secondary">
          {block.title}
        </p>
      )}
      <div className="relative overflow-hidden rounded-lg border border-border-subtle bg-surface-code">
        <div className="border-b border-border-subtle px-3.5 py-1.5">
          <span className={`font-sans text-[10px] uppercase tracking-widest ${colorClasses ? colorClasses.text : "text-text-muted"}`}>
            {block.language}
          </span>
        </div>
        {highlightedHtml ? (
          <div
            className="overflow-x-auto p-[14px_16px] [&_pre]:m-0 [&_pre]:bg-transparent [&_code]:text-[12.5px] [&_code]:leading-[1.7]"
            dangerouslySetInnerHTML={{ __html: highlightedHtml }}
          />
        ) : (
          <pre className="m-0 overflow-x-auto whitespace-pre p-[14px_16px]">
            <code className="font-sans text-[12.5px] leading-[1.7] text-code-text">
              {block.code}
            </code>
          </pre>
        )}
        <motion.div
          className="pointer-events-none absolute inset-0 animate-code-shimmer bg-gradient-to-r from-transparent via-white/[0.03] to-transparent"
          initial={{ opacity: 1 }}
          animate={isInView ? { opacity: 0 } : { opacity: 0 }}
          transition={{ duration: 0.1, delay: 1.2 }}
          style={{ backgroundSize: "200% 100%" }}
        />
      </div>
      {block.explanation && (
        <p className="mt-1.5 text-[12.5px] leading-relaxed italic text-text-muted">
          ↳ {block.explanation}
        </p>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
