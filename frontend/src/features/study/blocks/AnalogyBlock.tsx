import { motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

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
    <div ref={ref} className="group my-5">
      <StudyAccentCard accent={getBlockAccent("analogy")} padding="22px 24px">
        <div className="mb-4 flex items-baseline gap-3">
          <Eyebrow as="span" className="study-accent-label">
            Analogy
          </Eyebrow>
          <span
            className="serif text-fg"
            style={{ fontSize: 15, fontWeight: 500 }}
          >
            {block.title}
          </span>
        </div>

        <div className="mb-2 grid grid-cols-[1fr_auto_1fr] items-center gap-x-3">
          <Eyebrow as="span">{block.base_domain}</Eyebrow>
          <span />
          <Eyebrow as="span" className="text-right">
            {block.target_domain}
          </Eyebrow>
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
              className="grid grid-cols-[1fr_auto_1fr] items-center gap-x-3 py-2.5"
              style={{
                borderTop: "1px solid var(--edge-faint)",
              }}
              variants={rowVariants}
            >
              <p
                className="serif m-0 text-fg-secondary"
                style={{ fontSize: 14, lineHeight: 1.55 }}
              >
                {mapping.base}
              </p>
              <span className="mono text-fg-faint">{"\u2192"}</span>
              <p
                className="serif m-0 text-right text-fg-secondary"
                style={{ fontSize: 14, lineHeight: 1.55 }}
              >
                {mapping.target}
              </p>
            </motion.div>
          ))}
        </motion.div>

        <motion.div
          className="mt-4 pt-3"
          style={{
            borderTop: "1px solid var(--edge-faint)",
          }}
          initial={{ opacity: 0, y: 6 }}
          animate={isInView ? { opacity: 1, y: 0 } : { opacity: 0, y: 6 }}
          transition={{
            duration: 0.35,
            delay: block.mappings.length * 0.1 + 0.2,
          }}
        >
          <p
            className="m-0 text-fg-muted"
            style={{ fontSize: 13, lineHeight: 1.6 }}
          >
            <span
              className="mr-1.5"
              style={{ fontWeight: 550, color: "var(--warning)" }}
            >
              Where it breaks —
            </span>
            <InlineMarkdown>{block.breaks}</InlineMarkdown>
          </p>
        </motion.div>
      </StudyAccentCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
