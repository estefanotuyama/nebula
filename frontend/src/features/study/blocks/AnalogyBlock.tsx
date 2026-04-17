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

export function AnalogyBlock({ block }: AnalogyBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-4 rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-4 text-sm font-semibold text-foreground">
        {block.title}
      </p>

      <div className="mb-3 grid grid-cols-[1fr_auto_1fr] items-center gap-x-3">
        <span className="text-center text-[11px] font-semibold uppercase tracking-widest text-nebula-cyan">
          {block.base_domain}
        </span>
        <span className="text-text-muted" />
        <span className="text-center text-[11px] font-semibold uppercase tracking-widest text-nebula-amber">
          {block.target_domain}
        </span>
      </div>

      <motion.div
        className="flex flex-col gap-2"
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
            className="grid grid-cols-[1fr_auto_1fr] items-start gap-x-3"
            variants={rowVariants}
          >
            <motion.div
              className="rounded-lg border-l-2 border-l-nebula-cyan bg-nebula-cyan-bg px-3 py-2"
              initial={{ opacity: 0, x: -8 }}
              animate={isInView ? { opacity: 1, x: 0 } : { opacity: 0, x: -8 }}
              transition={{ duration: 0.3, delay: idx * 0.1 }}
            >
              <p className="text-[13px] leading-relaxed text-text-secondary">
                {mapping.base}
              </p>
            </motion.div>
            <motion.span
              className="mt-2 font-sans text-sm text-text-muted"
              initial={{ opacity: 0, scale: 0 }}
              animate={isInView ? { opacity: 1, scale: 1 } : { opacity: 0, scale: 0 }}
              transition={{ duration: 0.2, delay: idx * 0.1 + 0.15 }}
            >
              {"\u2192"}
            </motion.span>
            <motion.div
              className="rounded-lg border-l-2 border-l-nebula-amber bg-nebula-amber-bg px-3 py-2"
              initial={{ opacity: 0, x: 8 }}
              animate={isInView ? { opacity: 1, x: 0 } : { opacity: 0, x: 8 }}
              transition={{ duration: 0.3, delay: idx * 0.1 + 0.2 }}
            >
              <p className="text-[13px] leading-relaxed text-text-secondary">
                {mapping.target}
              </p>
            </motion.div>
          </motion.div>
        ))}
      </motion.div>

      <motion.div
        className="mt-4 rounded-lg border-l-2 border-l-nebula-rose bg-nebula-rose-bg p-[14px_18px]"
        initial={{ opacity: 0, y: 10 }}
        animate={isInView ? { opacity: 1, y: 0 } : { opacity: 0, y: 10 }}
        transition={{ duration: 0.35, delay: block.mappings.length * 0.1 + 0.3 }}
      >
        <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-rose">
          Where it breaks down
        </p>
        <p className="text-[13px] leading-relaxed text-text-secondary">
          <InlineMarkdown>{block.breaks}</InlineMarkdown>
        </p>
      </motion.div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
