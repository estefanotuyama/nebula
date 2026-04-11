import { cn } from "@/lib/utils"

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
  return (
    <div className="mb-6 flex items-center gap-1.5">
      {segments.map((segment, i) => {
        const isLast = i === segments.length - 1
        return (
          <div key={segment.id ?? "root"} className="flex items-center gap-1.5">
            {i > 0 && (
              <span className="text-[11px] text-text-muted">/</span>
            )}
            <span
              onClick={() => !isLast && onNavigate(segment.id)}
              className={cn(
                "text-xs transition-colors",
                isLast
                  ? "font-medium text-text-secondary"
                  : "cursor-pointer text-text-muted hover:text-text-secondary"
              )}
            >
              {segment.name}
            </span>
          </div>
        )
      })}
    </div>
  )
}
