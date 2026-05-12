import { useState } from "react"
import { Loader2, Pencil } from "lucide-react"

import {
  Eyebrow,
  GlassButton,
  LumDivider,
  NebCard,
} from "@/components/atmosphere"

import type { StudyOutline } from "./useStudyPlanner"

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
    <NebCard padding="26px 26px 22px">
      <div style={{ marginBottom: 18 }}>
        <Eyebrow style={{ marginBottom: 10 }}>Your study plan</Eyebrow>
        <h2
          className="serif text-fg"
          style={{
            margin: 0,
            fontSize: 26,
            fontWeight: 400,
            letterSpacing: "-0.018em",
          }}
        >
          {outline.title}
        </h2>
        <p
          className="text-fg-secondary"
          style={{
            margin: "8px 0 0",
            fontSize: 14,
            lineHeight: 1.6,
          }}
        >
          {outline.scope_summary}
        </p>
      </div>

      {outline.core_insight && (
        <div
          className="mb-[18px] rounded-[10px] px-3.5 py-3"
          style={{
            background: "rgba(255,255,255,0.03)",
            boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.06)",
          }}
        >
          <Eyebrow style={{ marginBottom: 6 }}>Core insight</Eyebrow>
          <p
            className="text-fg"
            style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6 }}
          >
            {outline.core_insight}
          </p>
        </div>
      )}

      {outline.prerequisites.length > 0 && (
        <div className="mb-[18px]">
          <Eyebrow style={{ marginBottom: 8 }}>
            What you should already know
          </Eyebrow>
          <div className="flex flex-wrap gap-1.5">
            {outline.prerequisites.map((item) => (
              <span
                key={item}
                className="text-fg-secondary"
                style={{
                  fontSize: 11.5,
                  padding: "4px 10px",
                  borderRadius: 999,
                  background: "rgba(255,255,255,0.04)",
                  boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.06)",
                }}
              >
                {item}
              </span>
            ))}
          </div>
        </div>
      )}

      <Eyebrow style={{ marginBottom: 12 }}>
        Sections ({outline.sections.length})
      </Eyebrow>
      <div className="flex flex-col gap-2">
        {outline.sections.map((section, idx) => (
          <div
            key={`${idx}-${section.heading}`}
            className="flex gap-3.5 rounded-[10px] px-3.5 py-3"
            style={{
              background: "rgba(255,255,255,0.025)",
              boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.05)",
            }}
          >
            <span
              className="mono shrink-0 text-fg-faint"
              style={{
                fontSize: 10,
                letterSpacing: "0.1em",
                marginTop: 2,
              }}
            >
              {String(idx + 1).padStart(2, "0")}
            </span>
            <div className="min-w-0 flex-1">
              <div
                className="text-fg"
                style={{
                  fontSize: 14,
                  fontWeight: 500,
                  marginBottom: 3,
                }}
              >
                {section.heading}
              </div>
              <div
                className="text-fg-secondary"
                style={{ fontSize: 13, marginBottom: 5 }}
              >
                {section.learning_goal}
              </div>
              {section.concepts.length > 0 && (
                <div
                  className="mono text-fg-faint"
                  style={{ fontSize: 10.5, letterSpacing: "0.04em" }}
                >
                  {section.concepts.join(" · ")}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <LumDivider strength="faint" style={{ margin: "20px 0" }} />

      {showFeedback ? (
        <div className="space-y-2">
          <textarea
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            rows={3}
            placeholder="What should change? (e.g. make it shorter, skip section 3, go deeper on X)"
            className="w-full resize-none rounded-[10px] px-3 py-2 text-fg outline-none placeholder:text-fg-muted"
            style={{
              fontSize: 13,
              background: "rgba(255,255,255,0.03)",
              boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.08)",
            }}
            disabled={busy}
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setShowFeedback(false)
                setFeedback("")
              }}
              disabled={busy}
              className="text-fg-muted hover:text-fg"
              style={{ fontSize: 13, padding: "6px 12px" }}
            >
              Cancel
            </button>
            <GlassButton
              primary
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
            </GlassButton>
          </div>
        </div>
      ) : (
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setShowFeedback(true)}
            disabled={busy}
            className="inline-flex items-center gap-1.5 text-fg-secondary hover:text-fg disabled:opacity-50"
            style={{ fontSize: 13 }}
          >
            <Pencil className="size-3.5" strokeWidth={1.75} />
            Tweak the plan
          </button>
          <GlassButton primary onClick={onConfirm} disabled={busy}>
            {isSubmitting ? (
              <>
                <Loader2 className="size-4 animate-spin" />
                Creating study…
              </>
            ) : (
              "Looks good — start →"
            )}
          </GlassButton>
        </div>
      )}
    </NebCard>
  )
}
