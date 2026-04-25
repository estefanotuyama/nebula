export interface BreadcrumbSegment {
  id: string | null
  name: string
}

interface LibraryBreadcrumbProps {
  segments: BreadcrumbSegment[]
  onNavigate: (id: string | null) => void
}

// v2: editorial header with breadcrumb above and a serif H1 for the
// current location. The serif treatment ties the page back to the new
// editorial type system used on Study pages — Library now reads as a
// curated index, not a folder browser.
export function LibraryBreadcrumb({
  segments,
  onNavigate,
}: LibraryBreadcrumbProps) {
  const ancestors = segments.slice(0, -1)
  const current = segments[segments.length - 1]

  return (
    <div>
      <div className="mb-2 flex h-4 items-center gap-1.5">
        {ancestors.map((segment, i) => (
          <div key={segment.id ?? "root"} className="flex items-center gap-1.5">
            {i > 0 && (
              <span className="text-[11px] text-text-muted">/</span>
            )}
            <button
              onClick={() => onNavigate(segment.id)}
              className="cursor-pointer font-sans text-[11px] uppercase tracking-[0.14em] text-text-muted transition-colors hover:text-foreground"
            >
              {segment.name}
            </button>
          </div>
        ))}
      </div>

      <h1 className="flex items-center gap-2.5 font-editorial text-[34px] font-medium leading-[1.1] tracking-tight text-foreground">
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
