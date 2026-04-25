import { motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { InlineMarkdown } from "./InlineMarkdown"
import { SourceBadge } from "./SourceBadge"

interface CalloutBlockProps {
  block: {
    type: "callout"
    variant: "definition" | "example" | "tip" | "warning" | "info"
    title: string | null
    content: string
    source_slides: number[]
  }
}

// v2: definition uses the brand violet (was generic slate); labels read as
// editorial small-caps; the left rule is a soft accent stripe rather than a
// loud border.
const calloutConfig = {
  definition: {
    label: "Definition",
    accent: "text-nebula-violet",
    rule: "bg-nebula-violet/60",
  },
  example: {
    label: "Example",
    accent: "text-nebula-amber",
    rule: "bg-nebula-amber/60",
  },
  tip: {
    label: "Tip",
    accent: "text-nebula-emerald",
    rule: "bg-nebula-emerald/60",
  },
  warning: {
    label: "Watch out",
    accent: "text-nebula-rose",
    rule: "bg-nebula-rose/60",
  },
  info: {
    label: "Note",
    accent: "text-nebula-cyan",
    rule: "bg-nebula-cyan/60",
  },
}

export function CalloutBlock({ block }: CalloutBlockProps) {
  const config = calloutConfig[block.variant]
  const { ref, isInView } = useBlockInView()

  return (
    <div
      ref={ref}
      className="group relative my-4 overflow-hidden rounded-xl border border-border-subtle bg-surface px-5 py-4"
    >
      {/* soft left accent rule \u2014 not a loud border */}
      <span className={`absolute inset-y-0 left-0 w-[3px] ${config.rule}`} aria-hidden />
      <motion.div
        className="mb-1.5 flex items-baseline gap-2"
        initial={{ opacity: 0, x: -6 }}
        animate={isInView ? { opacity: 1, x: 0 } : { opacity: 0, x: -6 }}
        transition={{ duration: 0.35, ease: "easeOut" }}
      >
        <span
          className={`text-[10px] font-bold uppercase tracking-[0.18em] ${config.accent}`}
        >
          {config.label}
        </span>
        {block.title && (
          <span className="text-[13.5px] font-semibold text-foreground">
            {block.title}
          </span>
        )}
      </motion.div>
      <motion.p
        className="m-0 text-[15.5px] leading-[1.65] text-text-secondary"
        initial={{ opacity: 0 }}
        animate={isInView ? { opacity: 1 } : { opacity: 0 }}
        transition={{ duration: 0.4, ease: "easeOut", delay: 0.15 }}
      >
        <InlineMarkdown>{block.content}</InlineMarkdown>
      </motion.p>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
