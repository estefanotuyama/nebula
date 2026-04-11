interface SourceBadgeProps {
  sourceSlides: number[]
}

export function SourceBadge({ sourceSlides }: SourceBadgeProps) {
  if (sourceSlides.length === 0) return null

  return (
    <div className="mt-2.5 flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
      {sourceSlides.map((slide) => (
        <span
          key={slide}
          className="font-mono text-[10px] tracking-[0.02em] text-text-muted"
        >
          s.{slide}
        </span>
      ))}
    </div>
  )
}