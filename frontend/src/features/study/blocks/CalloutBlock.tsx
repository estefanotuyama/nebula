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
    borderColor: "border-l-nebula-neutral",
    bgColor: "bg-nebula-neutral-bg",
    iconColor: "text-nebula-neutral",
  },
  example: {
    icon: "◇",
    borderColor: "border-l-nebula-amber",
    bgColor: "bg-nebula-amber-bg",
    iconColor: "text-nebula-amber",
  },
  tip: {
    icon: "→",
    borderColor: "border-l-nebula-green",
    bgColor: "bg-nebula-green-bg",
    iconColor: "text-nebula-green",
  },
  warning: {
    icon: "!",
    borderColor: "border-l-nebula-red",
    bgColor: "bg-nebula-red-bg",
    iconColor: "text-nebula-red",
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

  return (
    <div
      className={`group my-[18px] rounded-lg border-l-2 p-[14px_18px] ${config.bgColor} ${config.borderColor}`}
    >
      <div
        className={`mb-1.5 flex items-center gap-2 ${
          block.title ? "" : "invisible"
        }`}
      >
        <span
          className={`font-mono text-xs font-semibold ${config.iconColor}`}
        >
          {config.icon}
        </span>
        {block.title && (
          <span
            className={`font-mono text-[11.5px] font-semibold uppercase tracking-widest ${config.iconColor}`}
          >
            {block.title}
          </span>
        )}
      </div>
      <p className="m-0 text-[14px] leading-relaxed text-text-secondary">
        <InlineMarkdown>{block.content}</InlineMarkdown>
      </p>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}