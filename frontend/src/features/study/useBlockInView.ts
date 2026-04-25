import { useRef } from "react"
import { useInView, useReducedMotion } from "framer-motion"

interface UseBlockInViewOptions {
  once?: boolean
  amount?: number
  margin?: NonNullable<Parameters<typeof useInView>[1]>["margin"]
}

export function useBlockInView(options?: UseBlockInViewOptions) {
  const ref = useRef<HTMLDivElement>(null)
  const prefersReducedMotion = useReducedMotion()

  const isInView = useInView(ref, {
    once: options?.once ?? true,
    amount: options?.amount ?? 0.15,
    margin: options?.margin ?? "0px 0px -60px 0px",
  })

  return {
    ref,
    isInView: prefersReducedMotion ? true : isInView,
  }
}
