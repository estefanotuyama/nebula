import { motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface AnalogyBlockProps {
  block: {
    type: "analogy"
    title: string
    base_domain: string
    target_domain: string
    mappings: { base: string; target: string }[]
    breaks: string
    source_slides: number[]
  }
}

const rowVariants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0.3 } },
}

// v2: airier card; mapping rows separated by a faint dashed rule rather
// than two heavy tinted pills; \u201Cbreaks down\u201D footer is a small note,
// not another loud rose card.
export function AnalogyBlock({ block }: AnalogyBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-4 rounded-xl border border-border-subtle bg-surface p-6">
      <div className="mb-4 flex items-center gap-2">
        <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-nebula-amber">
          Analogy
        </span>
        <span className="text-[14px] font-semibold text-foreground">{block.title}</span>
      </div>

      <div className="mb-1 grid grid-cols-[1fr_auto_1fr] items-center gap-x-3">
        <span className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-nebula-cyan">
          {block.base_domain}
        </span>
        <span />
        <span className="text-right text-[10.5px] font-semibold uppercase tracking-[0.14em] text-nebula-amber">
          {block.target_domain}
        </span>
      </div>

      <motion.div
        className="flex flex-col"
        initial="hidden"
        animate={isInView ? "visible" : "hidden"}
        variants={{
          hidden: { opacity: 0 },
          visible: {
            opacity: 1,
            transition: { staggerChildren: 0.1, duration: 0.2 },
          },
        }}
      >
        {block.mappings.map((mapping, idx) => (
          <motion.div
            key={idx}
            className="grid grid-cols-[1fr_auto_1fr] items-center gap-x-3 border-t border-dashed border-border-subtle py-2.5"
            variants={rowVariants}
          >
            <p className="m-0 text-[13.5px] font-medium leading-relaxed text-nebula-cyan">
              {mapping.base}
            </p>
            <span className="text-text-muted">{"\u2192"}</span>
            <p className="m-0 text-right text-[13.5px] font-medium leading-relaxed text-nebula-amber">
              {mapping.target}
            </p>
          </motion.div>
        ))}
      </motion.div>

      <motion.div
        className="mt-4 border-t border-border-subtle pt-3"
        initial={{ opacity: 0, y: 6 }}
        animate={isInView ? { opacity: 1, y: 0 } : { opacity: 0, y: 6 }}
        transition={{ duration: 0.35, delay: block.mappings.length * 0.1 + 0.2 }}
      >
        <p className="m-0 text-[12.5px] leading-relaxed text-text-muted">
          <span className="font-semibold text-nebula-rose">Where it breaks \u2014 </span>
          <InlineMarkdown>{block.breaks}</InlineMarkdown>
        </p>
      </motion.div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
