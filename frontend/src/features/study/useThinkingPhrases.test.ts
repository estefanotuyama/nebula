import { act, renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { THINKING_PHRASES } from "@/lib/thinking-phrases"

import { useThinkingPhrases } from "./useThinkingPhrases"

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
})

describe("useThinkingPhrases", () => {
  it("returns a phrase from the list", () => {
    const { result } = renderHook(() => useThinkingPhrases(true))

    expect(THINKING_PHRASES).toContain(result.current.phrase)
    expect(result.current.isTransitioning).toBe(false)
  })

  it("cycles to a new phrase after interval", () => {
    const { result } = renderHook(() => useThinkingPhrases(true))

    const firstPhrase = result.current.phrase

    // Advance well past max interval (6s) + fade (400ms) to ensure a full cycle
    act(() => vi.advanceTimersByTime(7000))

    // After a full cycle, phrase should have changed
    expect(THINKING_PHRASES).toContain(result.current.phrase)
    expect(result.current.isTransitioning).toBe(false)
    if (THINKING_PHRASES.length > 1) {
      expect(result.current.phrase).not.toBe(firstPhrase)
    }
  })

  it("does not transition when inactive", () => {
    const { result } = renderHook(() => useThinkingPhrases(false))

    expect(result.current.isTransitioning).toBe(false)

    act(() => vi.advanceTimersByTime(10000))

    expect(result.current.isTransitioning).toBe(false)
  })

  it("stops cycling when active becomes false", () => {
    const { result, rerender } = renderHook(
      ({ active }) => useThinkingPhrases(active),
      { initialProps: { active: true } },
    )

    const firstPhrase = result.current.phrase

    rerender({ active: false })

    act(() => vi.advanceTimersByTime(10000))

    // Phrase should not have changed, not transitioning
    expect(result.current.phrase).toBe(firstPhrase)
    expect(result.current.isTransitioning).toBe(false)
  })
})
