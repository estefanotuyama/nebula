import { useCallback, useRef, useState } from "react"

interface UseResizablePanelOptions {
  storageKey: string
  minWidth: number
  maxWidth: number
  defaultWidth: number
}

function loadWidth(
  storageKey: string,
  min: number,
  max: number,
  fallback: number,
): number {
  const storage =
    typeof window !== "undefined" &&
    typeof window.localStorage?.getItem === "function"
      ? window.localStorage
      : null
  const stored = storage?.getItem(storageKey)
  if (stored) {
    const parsed = Number(stored)
    if (!Number.isNaN(parsed) && parsed >= min && parsed <= max) return parsed
  }
  return fallback
}

export function useResizablePanel({
  storageKey,
  minWidth,
  maxWidth,
  defaultWidth,
}: UseResizablePanelOptions) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(() =>
    loadWidth(storageKey, minWidth, maxWidth, defaultWidth),
  )
  const widthRef = useRef(width)

  const handlePointerDown = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault()
      ;(e.target as HTMLElement).setPointerCapture?.(e.pointerId)

      const panel = panelRef.current
      if (!panel) return

      document.body.style.cursor = "col-resize"
      document.body.style.userSelect = "none"
      panel.classList.add("select-none")
      const previousTransition = panel.style.transition
      panel.style.transition = "none"

      let rafId = 0
      let latestX = 0

      function onPointerMove(ev: PointerEvent) {
        latestX = ev.clientX
        if (rafId) return
        rafId = requestAnimationFrame(() => {
          rafId = 0
          const w = Math.min(
            maxWidth,
            Math.max(minWidth, window.innerWidth - latestX),
          )
          widthRef.current = w
          panel!.style.width = `${w}px`
        })
      }

      function onPointerUp() {
        if (rafId) cancelAnimationFrame(rafId)
        document.body.style.cursor = ""
        document.body.style.userSelect = ""
        panel!.classList.remove("select-none")
        panel!.style.transition = previousTransition
        setWidth(widthRef.current)
        if (typeof window.localStorage?.setItem === "function") {
          window.localStorage.setItem(storageKey, String(widthRef.current))
        }
        document.removeEventListener("pointermove", onPointerMove)
        document.removeEventListener("pointerup", onPointerUp)
      }

      document.addEventListener("pointermove", onPointerMove)
      document.addEventListener("pointerup", onPointerUp)
    },
    [storageKey, minWidth, maxWidth],
  )

  return { panelRef, width, handlePointerDown }
}
