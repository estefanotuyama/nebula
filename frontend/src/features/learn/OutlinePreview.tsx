import { useState } from "react"
import { Loader2, Sparkles, Wand2 } from "lucide-react"

import { NebCard } from "@/components/atmosphere/neb-card"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

import type {
  SectionColor,
  StudyOutline,
} from "./useStudyPlanner"

const COLOR_CLASSES: Record<
  SectionColor,
  { dot: string; ring: string; label: string }
> = {
  emerald: {
    dot: "bg-nebula-emerald",
    ring: "ring-nebula-emerald/40",
    label: "text-nebula-emerald",
  },
  amber: {
    dot: "bg-nebula-amber",
    ring: "ring-nebula-amber/40",
    label: "text-nebula-amber",
  },
  rose: {
    dot: "bg-nebula-rose",
    ring: "ring-nebula-rose/40",
    label: "text-nebula-rose",
  },
  cyan: {
    dot: "bg-nebula-cyan",
    ring: "ring-nebula-cyan/40",
    label: "text-nebula-cyan",
  },
  violet: {
    dot: "bg-nebula-violet",
    ring: "ring-nebula-violet/40",
    label: "text-nebula-violet",
  },
  slate: {
    dot: "bg-nebula-slate",
    ring: "ring-nebula-slate/40",
    label: "text-nebula-slate",
  },
}

interface OutlinePreviewProps {
  outline: StudyOutline
  isPlanning: boolean
  isSubmitting: boolean
  onConfirm: () => void
  onTweak: (feedback: string) => void
}

export function OutlinePreview({
  outline,
  isPlanning,
  isSubmitting,
  onConfirm,
  onTweak,
}: OutlinePreviewProps) {
  const [showFeedback, setShowFeedback] = useState(false)
  const [feedback, setFeedback] = useState("")
  const busy = isPlanning || isSubmitting

  function handleSubmitFeedback() {
    const trimmed = feedback.trim()
    if (!trimmed) return
    onTweak(trimmed)
    setFeedback("")
    setShowFeedback(false)
  }

  return (
    <NebCard padding="28px 28px 24px" className="space-y-6">
      <header className="space-y-2">
        <p className="text-xs uppercase tracking-[0.18em] text-fg-muted">
          Your study plan
        </p>
        <h2 className="text-2xl font-semibold leading-tight text-fg">
          {outline.title}
        </h2>
        <p className="text-sm leading-relaxed text-fg-secondary">
          {outline.scope_summary}
        </p>
      </header>

      <div className="rounded-xl border border-edge-faint bg-bg-elev/60 px-4 py-3">
        <div className="flex items-center gap-2 text-xs uppercase tracking-[0.16em] text-fg-muted">
          <Sparkles className="size-3.5" />
          Core idea
        </div>
        <p className="mt-1.5 text-sm leading-relaxed text-fg">
          {outline.core_insight}
        </p>
      </div>

      {outline.prerequisites.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs uppercase tracking-[0.16em] text-fg-muted">
            What you should already know
          </p>
          <div className="flex flex-wrap gap-1.5">
            {outline.prerequisites.map((item) => (
              <span
                key={item}
                className="rounded-md border border-edge-faint bg-surface px-2 py-1 text-xs text-fg-secondary"
              >
                {item}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-2">
        <p className="text-xs uppercase tracking-[0.16em] text-fg-muted">
          Sections ({outline.sections.length})
        </p>
        <ol className="space-y-2.5">
          {outline.sections.map((section, idx) => {
            const colorClass = COLOR_CLASSES[section.color]
            return (
              <li
                key={`${idx}-${section.heading}`}
                className="rounded-lg border border-edge-faint bg-bg-elev/40 px-4 py-3"
              >
                <div className="flex items-start gap-3">
                  <span
                    className={cn(
                      "mt-1.5 inline-block size-2 shrink-0 rounded-full ring-2",
                      colorClass.dot,
                      colorClass.ring,
                    )}
                    aria-hidden
                  />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                      <span className="text-xs text-fg-muted">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                      <h3 className="text-sm font-medium text-fg">
                        {section.heading}
                      </h3>
                    </div>
                    <p className="text-sm text-fg-secondary">
                      {section.learning_goal}
                    </p>
                    {section.concepts.length > 0 && (
                      <p className="text-xs text-fg-muted">
                        {section.concepts.join(" · ")}
                      </p>
                    )}
                  </div>
                </div>
              </li>
            )
          })}
        </ol>
      </div>

      {showFeedback ? (
        <div className="space-y-2">
          <textarea
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            rows={3}
            placeholder="What should change? (e.g. make it shorter, skip section 3, go deeper on X)"
            className="w-full resize-none rounded-lg border border-edge bg-bg-elev px-3 py-2 text-sm text-fg outline-none placeholder:text-fg-muted focus:border-edge-strong"
            disabled={busy}
          />
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setShowFeedback(false)
                setFeedback("")
              }}
              disabled={busy}
            >
              Cancel
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={handleSubmitFeedback}
              disabled={busy || !feedback.trim()}
            >
              {isPlanning ? (
                <>
                  <Loader2 className="size-3.5 animate-spin" />
                  Replanning…
                </>
              ) : (
                "Replan"
              )}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col-reverse gap-2 border-t border-edge-faint pt-4 sm:flex-row sm:justify-between">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setShowFeedback(true)}
            disabled={busy}
            className="text-fg-secondary hover:text-fg"
          >
            <Wand2 className="size-3.5" />
            Tweak the plan
          </Button>
          <Button
            type="button"
            onClick={onConfirm}
            disabled={busy}
          >
            {isSubmitting ? (
              <>
                <Loader2 className="size-4 animate-spin" />
                Creating study…
              </>
            ) : (
              "Looks good — start"
            )}
          </Button>
        </div>
      )}
    </NebCard>
  )
}
