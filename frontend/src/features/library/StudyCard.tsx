interface StudyCardProps {
  title: string | null
  summary: string | null
  totalSlides: number | null
  language: string
  createdAt: string
  onClick: () => void
}

function formatDate(iso: string): string {
  const date = new Date(iso)
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
}

export function StudyCard({
  title,
  summary,
  totalSlides,
  language,
  createdAt,
  onClick,
}: StudyCardProps) {
  return (
    <div
      onClick={onClick}
      className="flex min-h-[110px] cursor-pointer flex-col justify-between rounded-xl border border-border bg-surface p-5 transition-all hover:bg-surface-hover"
    >
      <div>
        <p className="text-[14.5px] font-semibold leading-tight text-foreground">
          {title ?? "Untitled"}
        </p>
        {summary && (
          <p className="mt-1 text-[12.5px] leading-relaxed text-text-muted">
            {summary}
          </p>
        )}
      </div>
      <div className="mt-3 flex items-center gap-2">
        {totalSlides !== null && (
          <>
            <span className="font-mono text-[10.5px] text-text-muted">
              {totalSlides} slides
            </span>
            <span className="text-[10px] text-text-muted">·</span>
          </>
        )}
        <span className="font-mono text-[10.5px] text-text-muted">
          {language.toUpperCase()}
        </span>
        <span className="text-[10px] text-text-muted">·</span>
        <span className="font-mono text-[10.5px] text-text-muted">
          {formatDate(createdAt)}
        </span>
      </div>
    </div>
  )
}
