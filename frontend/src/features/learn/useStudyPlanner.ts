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

export interface OutlineSection {
  heading: string
  color: SectionColor
  learning_goal: string
  concepts: string[]
  suggested_blocks: string[]
  pedagogy_notes: string
}

export interface StudyOutline {
  title: string
  scope_summary: string
  core_insight: string
  prerequisites: string[]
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
