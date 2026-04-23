export interface BreadcrumbSegment {
  id: string | null
  name: string
}

interface LibraryBreadcrumbProps {
  segments: BreadcrumbSegment[]
  onNavigate: (id: string | null) => void
}

export function LibraryBreadcrumb({
  segments,
  onNavigate,
}: LibraryBreadcrumbProps) {
  const ancestors = segments.slice(0, -1)
  const current = segments[segments.length - 1]

  return (
    <div>
      <div className="mb-1.5 flex h-4 items-center gap-1.5">
        {ancestors.map((segment, i) => (
          <div key={segment.id ?? "root"} className="flex items-center gap-1.5">
            {i > 0 && (
              <span className="text-[11px] text-text-muted">/</span>
            )}
            <button
              onClick={() => onNavigate(segment.id)}
              className="cursor-pointer text-xs text-text-muted transition-colors hover:text-text-secondary"
            >
              {segment.name}
            </button>
          </div>
        ))}
      </div>

      <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-foreground">
        {ancestors.length > 0 && (
          <button
            onClick={() => onNavigate(ancestors[ancestors.length - 1].id)}
            className="text-text-muted transition-colors hover:text-foreground"
            aria-label="Go back"
          >
            ←
          </button>
        )}
        {current.name}
      </h1>
    </div>
  )
}
