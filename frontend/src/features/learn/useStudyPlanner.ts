import { useCallback, useState } from "react"

import { apiFetch } from "@/lib/api"

import type { IntakeChatMessage } from "./useIntakeChatStream"

export type SectionColor =
  | "emerald"
  | "amber"
  | "rose"
  | "cyan"
  | "violet"
  | "slate"

// Server-side caps (enforced via Pydantic on the planner output and on
// client-submitted outlines): max 8 sections, each section max 10 concepts /
// 8 planned blocks. estimated_block_count between 10 and 40.
// Client trusts the server — no validation needed here.

export type PlannedBlockType =
  | "text"
  | "callout"
  | "key_points"
  | "comparison"
  | "timeline"
  | "diagram"
  | "formula"
  | "code"
  | "interactive"
  | "quiz"
  | "analogy"
  | "worked_example"
  | "misconception"
  | "predict_reveal"

// Interactive widget kinds — server-side, the choice is encoded in the brief
// prefix (e.g. "slider_chart: ...") rather than a separate field. Kept here
// for downstream consumers that need the typed union; the planner payload
// itself does not carry it.
export type InteractiveWidgetType =
  | "slider_chart"
  | "toggle_comparison"
  | "input_output"
  | "step_simulator"

export interface PlannedBlock {
  type: PlannedBlockType
  brief: string
}

export interface OutlineSection {
  heading: string
  color: SectionColor
  learning_goal: string
  concepts: string[]
  blocks: PlannedBlock[]
}

export interface StudyOutline {
  title: string
  scope_summary: string
  core_insight: string
  prerequisites: string[]
  preamble_blocks: PlannedBlock[]
  sections: OutlineSection[]
  estimated_block_count: number
}

interface UseStudyPlannerReturn {
  outline: StudyOutline | null
  isPlanning: boolean
  planError: string | null
  requestPlan: (
    transcript: IntakeChatMessage[],
    language: string,
    feedback?: string,
  ) => Promise<StudyOutline | null>
  reset: () => void
}

export function useStudyPlanner(): UseStudyPlannerReturn {
  const [outline, setOutline] = useState<StudyOutline | null>(null)
  const [isPlanning, setIsPlanning] = useState(false)
  const [planError, setPlanError] = useState<string | null>(null)

  const requestPlan = useCallback(
    async (
      transcript: IntakeChatMessage[],
      language: string,
      feedback?: string,
    ): Promise<StudyOutline | null> => {
      setIsPlanning(true)
      setPlanError(null)

      try {
        const result = await apiFetch<StudyOutline>("/learn/plan", {
          method: "POST",
          body: JSON.stringify({
            transcript,
            language,
            feedback: feedback?.trim() || null,
          }),
        })
        setOutline(result)
        return result
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Failed to plan study"
        setPlanError(message)
        return null
      } finally {
        setIsPlanning(false)
      }
    },
    [],
  )

  const reset = useCallback(() => {
    setOutline(null)
    setIsPlanning(false)
    setPlanError(null)
  }, [])

  return { outline, isPlanning, planError, requestPlan, reset }
}
