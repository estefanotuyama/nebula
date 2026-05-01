interface SourceBadgeProps {
  sourceSlides: number[]
}

export function SourceBadge({ sourceSlides }: SourceBadgeProps) {
  if (sourceSlides.length === 0) return null

  return (
    <div className="mt-2.5 flex gap-1 translate-x-2 opacity-0 transition-all duration-200 group-hover:translate-x-0 group-hover:opacity-100">
      {sourceSlides.map((slide) => (
        <span
          key={slide}
          className="mono text-fg-faint"
          style={{ fontSize: 10, letterSpacing: "0.04em" }}
        >
          s.{slide}
        </span>
      ))}
    </div>
  )
}
