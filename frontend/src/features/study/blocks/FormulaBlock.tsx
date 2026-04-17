import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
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

export function FormulaBlock({ block, sectionColor }: FormulaBlockProps) {
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null

  return (
    <div className={`group my-4 rounded-lg ${colorClasses ? `border-t-2 ${colorClasses.borderTop}` : "border border-border"} bg-surface p-5 text-center`}>
      <div className="py-2 text-base font-medium text-foreground font-mono">
        {block.latex}
      </div>
      {block.description && (
        <p className="mt-2 text-[13px] leading-relaxed italic text-text-secondary">
          {block.description}
        </p>
      )}
      {block.variables && block.variables.length > 0 && (
        <div className="mt-3 flex flex-wrap justify-center gap-x-5 gap-y-2">
          {block.variables.map((v, i) => (
            <div key={i} className="flex items-center gap-1.5">
              <span className="font-mono text-xs font-semibold text-foreground">
                {v.symbol}
              </span>
              <span className="text-[11.5px] text-text-muted">{v.meaning}</span>
            </div>
          ))}
        </div>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
