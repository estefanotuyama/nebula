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

const calloutConfig = {
  definition: {
    icon: "◈",
    borderColor: "border-l-nebula-slate",
    bgColor: "bg-nebula-slate-bg",
    iconColor: "text-nebula-slate",
  },
  example: {
    icon: "◇",
    borderColor: "border-l-nebula-amber",
    bgColor: "bg-nebula-amber-bg",
    iconColor: "text-nebula-amber",
  },
  tip: {
    icon: "→",
    borderColor: "border-l-nebula-emerald",
    bgColor: "bg-nebula-emerald-bg",
    iconColor: "text-nebula-emerald",
  },
  warning: {
    icon: "!",
    borderColor: "border-l-nebula-rose",
    bgColor: "bg-nebula-rose-bg",
    iconColor: "text-nebula-rose",
  },
  info: {
    icon: "i",
    borderColor: "border-l-nebula-cyan",
    bgColor: "bg-nebula-cyan-bg",
    iconColor: "text-nebula-cyan",
  },
}

export function CalloutBlock({ block }: CalloutBlockProps) {
  const config = calloutConfig[block.variant]
  const { ref, isInView } = useBlockInView()

  return (
    <div
      ref={ref}
      className={`group my-4 overflow-hidden rounded-lg border-l-2 p-[14px_18px] ${config.bgColor} ${config.borderColor}`}
    >
      {block.title && (
        <motion.div
          className="mb-1.5 flex items-center gap-2"
          initial={{ opacity: 0, x: -6 }}
          animate={isInView ? { opacity: 1, x: 0 } : { opacity: 0, x: -6 }}
          transition={{ duration: 0.35, ease: "easeOut" }}
        >
          <motion.span
            className={`font-sans text-xs font-semibold ${config.iconColor}`}
            initial={{ scale: 0 }}
            animate={isInView ? { scale: 1 } : { scale: 0 }}
            transition={{ duration: 0.3, ease: [0.34, 1.56, 0.64, 1], delay: 0.1 }}
          >
            {config.icon}
          </motion.span>
          <span
            className={`font-sans text-[11.5px] font-semibold uppercase tracking-widest ${config.iconColor}`}
          >
            {block.title}
          </span>
        </motion.div>
      )}
      <motion.p
        className="m-0 text-[16px] leading-[26px] text-text-secondary"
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