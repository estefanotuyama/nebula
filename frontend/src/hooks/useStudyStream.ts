import { useEffect, useRef, useState } from "react"

import { BASE_URL } from "@/lib/api"

export interface StreamProgress {
  step: string
  progress: number
  message: string
}

interface UseStudyStreamReturn {
  progress: StreamProgress | null
  thoughtSummary: string | null
  isStreaming: boolean
  error: string | null
  isComplete: boolean
}

export function useStudyStream(
  studyId: string,
  shouldConnect: boolean,
): UseStudyStreamReturn {
  const [progress, setProgress] = useState<StreamProgress | null>(null)
  const [thoughtSummary, setThoughtSummary] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isComplete, setIsComplete] = useState(false)
  const eventSourceRef = useRef<EventSource | null>(null)

  useEffect(() => {
    if (!shouldConnect || !studyId) return

    const es = new EventSource(`${BASE_URL}/studies/${studyId}/stream`)
    eventSourceRef.current = es

    es.addEventListener("progress", (e) => {
      const data = JSON.parse(e.data) as StreamProgress
      setProgress(data)
    })

    es.addEventListener("thought", (e) => {
      const data = JSON.parse(e.data) as { text: string }
      setThoughtSummary(data.text)
    })

    es.addEventListener("complete", () => {
      setIsComplete(true)
      es.close()
      eventSourceRef.current = null
    })

    es.addEventListener("error", (e) => {
      if (e instanceof MessageEvent && e.data) {
        const data = JSON.parse(e.data) as { message: string }
        setError(data.message)
      } else {
        setError("Connection lost")
      }
      es.close()
      eventSourceRef.current = null
    })

    return () => {
      es.close()
      eventSourceRef.current = null
    }
  }, [studyId, shouldConnect])

  const isStreaming = shouldConnect && !isComplete && !error

  return { progress, thoughtSummary, isStreaming, error, isComplete }
}
