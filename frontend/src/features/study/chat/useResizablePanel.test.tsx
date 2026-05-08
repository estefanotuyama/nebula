import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useResizablePanel } from "@/features/study/chat/useResizablePanel"

function Probe() {
  const { panelRef, width, handlePointerDown } = useResizablePanel({
    storageKey: "test-panel-width",
    minWidth: 320,
    maxWidth: 720,
    defaultWidth: 400,
  })

  return (
    <div ref={panelRef} data-testid="panel" style={{ width }}>
      <button
        type="button"
        data-testid="handle"
        onPointerDown={handlePointerDown}
      />
    </div>
  )
}

describe("useResizablePanel", () => {
  beforeEach(() => {
    const store = new Map<string, string>()
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => store.set(key, value),
        clear: () => store.clear(),
      },
    })
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      value: 1000,
    })
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
      callback(0)
      return 1
    })
    vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it("updates the rendered width while dragging and stores it on release", async () => {
    render(<Probe />)

    fireEvent.pointerDown(screen.getByTestId("handle"), { pointerId: 1 })
    fireEvent.pointerMove(document, { clientX: 550 })

    await waitFor(() =>
      expect(screen.getByTestId("panel")).toHaveStyle({ width: "450px" }),
    )

    fireEvent.pointerUp(document)

    expect(window.localStorage.getItem("test-panel-width")).toBe("450")
  })
})
