import { useCallback, useEffect, useRef, useState } from "react"

import { THINKING_PHRASES } from "@/lib/thinking-phrases"

interface UseThinkingPhrasesReturn {
  phrase: string
  isTransitioning: boolean
}

function randomIndex(exclude: number): number {
  const max = THINKING_PHRASES.length
  let idx = Math.floor(Math.random() * max)
  while (idx === exclude) {
    idx = Math.floor(Math.random() * max)
  }
  return idx
}

function randomInterval(): number {
  return 4500 + Math.random() * 4500
}

const FADE_DURATION = 400

const INITIAL_INDEX = Math.floor(Math.random() * THINKING_PHRASES.length)

export function useThinkingPhrases(active: boolean): UseThinkingPhrasesReturn {
  const lastIndexRef = useRef(INITIAL_INDEX)
  const [phrase, setPhrase] = useState(THINKING_PHRASES[INITIAL_INDEX])
  const [isTransitioning, setIsTransitioning] = useState(false)
  const cycleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const fadeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const clearTimers = useCallback(() => {
    if (cycleTimerRef.current) clearTimeout(cycleTimerRef.current)
    if (fadeTimerRef.current) clearTimeout(fadeTimerRef.current)
    cycleTimerRef.current = null
    fadeTimerRef.current = null
  }, [])

  useEffect(() => {
    if (!active) {
      clearTimers()
      return
    }

    function scheduleCycle() {
      cycleTimerRef.current = setTimeout(() => {
        setIsTransitioning(true)

        fadeTimerRef.current = setTimeout(() => {
          const idx = randomIndex(lastIndexRef.current)
          lastIndexRef.current = idx
          setPhrase(THINKING_PHRASES[idx])
          setIsTransitioning(false)
          scheduleCycle()
        }, FADE_DURATION)
      }, randomInterval())
    }

    scheduleCycle()
    return clearTimers
  }, [active, clearTimers])

  // When not active, always report as not transitioning
  return { phrase, isTransitioning: active && isTransitioning }
}
