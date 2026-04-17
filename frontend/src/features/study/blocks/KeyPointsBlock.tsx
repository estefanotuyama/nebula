import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { SourceBadge } from "./SourceBadge"

interface KeyPointsBlockProps {
  block: {
    type: "key_points"
    title: string | null
    items: { text: string; icon: string | null }[]
    source_slides: number[]
  }
  sectionColor?: NebulaColor
}

export function KeyPointsBlock({ block, sectionColor }: KeyPointsBlockProps) {
  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null

  return (
    <div className={`group my-4 rounded-lg ${colorClasses ? `border-l-2 ${colorClasses.borderLeft} ${colorClasses.bg}` : "border border-border bg-surface"} p-[18px_22px]`}>
      {block.title && (
        <p className={`m-0 mb-3 text-[11px] font-semibold uppercase tracking-widest ${colorClasses ? colorClasses.text : "text-text-muted"}`}>
          {block.title}
        </p>
      )}
      <div className="flex flex-col gap-2">
        {block.items.slice(0, 7).map((item, index) => (
          <div key={index} className="flex gap-2.5 align-baseline">
            <span className={`flex-shrink-0 font-mono text-xs ${colorClasses ? colorClasses.text : "text-text-muted"}`}>
              {item.icon || "·"}
            </span>
            <span className="text-sm leading-relaxed text-text-secondary">
              {item.text}
            </span>
          </div>
        ))}
      </div>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}