interface SourceBadgeProps {
  // Nullable because topic-mode studies have no slides — workers emit
  // `source_slides: null`, which serializes through to here. The per-block
  // type annotations claim `number[]` for legacy reasons; the runtime truth
  // is wider, so guard here rather than trust the type.
  sourceSlides: number[] | null | undefined
}

export function SourceBadge({ sourceSlides }: SourceBadgeProps) {
  if (!sourceSlides || sourceSlides.length === 0) return null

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
