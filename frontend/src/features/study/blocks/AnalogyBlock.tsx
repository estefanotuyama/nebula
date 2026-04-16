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

export function AnalogyBlock({ block }: AnalogyBlockProps) {
  return (
    <div className="group my-[22px] rounded-[10px] border border-border bg-surface p-[22px]">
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

      <div className="flex flex-col gap-2">
        {block.mappings.map((mapping, idx) => (
          <div
            key={idx}
            className="grid grid-cols-[1fr_auto_1fr] items-start gap-x-3"
          >
            <div className="rounded-lg border-l-2 border-l-nebula-cyan bg-nebula-cyan-bg px-3 py-2">
              <p className="text-[13px] leading-relaxed text-text-secondary">
                {mapping.base}
              </p>
            </div>
            <span className="mt-2 font-mono text-sm text-text-muted">
              {"\u2192"}
            </span>
            <div className="rounded-lg border-l-2 border-l-nebula-amber bg-nebula-amber-bg px-3 py-2">
              <p className="text-[13px] leading-relaxed text-text-secondary">
                {mapping.target}
              </p>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 rounded-lg border-l-2 border-l-nebula-red bg-nebula-red-bg p-[14px_18px]">
        <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-nebula-red">
          Where it breaks down
        </p>
        <p className="text-[13px] leading-relaxed text-text-secondary">
          <InlineMarkdown>{block.breaks}</InlineMarkdown>
        </p>
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
