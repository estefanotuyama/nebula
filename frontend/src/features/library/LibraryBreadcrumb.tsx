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
    if (segments.length <= 1) return null

    const ancestors = segments.slice(0, -1)
    const current = segments[segments.length - 1]
    const previous = ancestors[ancestors.length - 1]

    return (
        <button
            type="button"
            onClick={() => onNavigate(previous.id)}
            className="flex items-center gap-2 text-fg-muted transition-colors hover:text-fg"
            style={{ fontSize: 12.5 }}
            aria-label={`Back to ${previous.name}`}
        >
            <span>←</span>
            <span>{previous.name}</span>
            <span className="text-fg-faint">/</span>
            <span className="text-fg-secondary">{current.name}</span>
        </button>
    )
}
