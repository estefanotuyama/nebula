import { cn } from "@/lib/utils"
import { type StreamProgress } from "@/hooks/useStudyStream"
import { useThinkingPhrases } from "@/features/study/useThinkingPhrases"

export function GenerationProgress({
  progress,
}: {
  progress: StreamProgress | null
}) {
  const percent = progress?.progress ?? 0
  const step = progress?.step ?? ""
  const isGenerating = progress === null || step === "generating"
  const { phrase, isTransitioning } = useThinkingPhrases(isGenerating)

  const displayMessage = isGenerating
    ? phrase
    : progress?.message ?? "Starting..."

  return (
    <div
      role="status"
      className={cn(
        "rounded-xl border bg-surface px-6 py-10 text-center",
        isGenerating
          ? "animate-thinking-glow border-border"
          : "border-transparent",
      )}
    >
      <div className="mb-1 flex h-6 items-center justify-center" aria-live="polite">
        <p
          className={cn(
            "text-sm font-medium text-foreground transition-opacity duration-400",
            isTransitioning ? "opacity-0" : "opacity-100",
          )}
        >
          {displayMessage}
        </p>
      </div>

      {isGenerating && (
        <div data-testid="thinking-dots" className="mb-3 flex items-center justify-center gap-1.5">
          {[0, 200, 400].map((delay) => (
            <span
              key={delay}
              className="inline-block h-1 w-1 rounded-full bg-text-muted animate-thinking-dot-pulse"
              style={{ animationDelay: `${delay}ms` }}
            />
          ))}
        </div>
      )}

      {!isGenerating && (
        <p className="mb-4 text-xs text-text-muted capitalize">{step}</p>
      )}

      <div className="mx-auto h-1.5 max-w-xs rounded-full bg-border">
        <div
          className="h-full rounded-full bg-nebula-primary transition-all duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}
