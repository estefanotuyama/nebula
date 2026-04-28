import { useEffect, useMemo, useRef, useState } from "react"
import { ChevronDown } from "lucide-react"

import { Eyebrow, NebCard } from "@/components/atmosphere"
import type { TocSection } from "@/features/study/toc"
import { cn } from "@/lib/utils"

interface StudyOutlineProps {
  sections: TocSection[]
  activeId: string | null
  onJump: (id: string) => void
}

function isEditableTarget(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false

  const tagName = target.tagName.toLowerCase()
  return (
    tagName === "input" ||
    tagName === "textarea" ||
    tagName === "select" ||
    target.isContentEditable
  )
}

function pad2(n: number) {
  return n.toString().padStart(2, "0")
}

function SectionDot({
  state,
  size = "md",
}: {
  state: "active" | "done" | "upcoming"
  size?: "sm" | "md"
}) {
  const dimension = size === "sm" ? 5 : 6
  const background =
    state === "active" || state === "done"
      ? "rgba(244, 245, 251, 0.95)"
      : "rgba(244, 245, 251, 0.18)"
  const boxShadow =
    state === "active" ? "0 0 10px rgba(244, 245, 251, 0.55)" : "none"

  return (
    <span
      aria-hidden
      className="inline-block shrink-0 rounded-full"
      style={{
        width: dimension,
        height: dimension,
        background,
        boxShadow,
      }}
    />
  )
}

export function StudyOutline({ sections, activeId, onJump }: StudyOutlineProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [focusedIndex, setFocusedIndex] = useState(0)
  const pillRef = useRef<HTMLButtonElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const rowRefs = useRef<Array<HTMLButtonElement | null>>([])

  const activeIndex = useMemo(() => {
    if (!activeId) return 0
    const index = sections.findIndex((section) => section.id === activeId)
    return index >= 0 ? index : 0
  }, [activeId, sections])

  const activeSection = sections[activeIndex] ?? sections[0]
  const readCount = activeIndex

  useEffect(() => {
    if (!isOpen) return
    const row = rowRefs.current[focusedIndex]
    row?.focus()
  }, [focusedIndex, isOpen])

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== "o") return
      if (event.metaKey || event.ctrlKey || event.altKey) return
      if (isEditableTarget(event.target)) return

      event.preventDefault()
      if (isOpen) {
        setIsOpen(false)
      } else {
        setFocusedIndex(activeIndex)
        setIsOpen(true)
      }
    }

    document.addEventListener("keydown", onKeyDown)
    return () => document.removeEventListener("keydown", onKeyDown)
  }, [activeIndex, isOpen])

  useEffect(() => {
    if (!isOpen) return

    function closeAndRestoreFocus() {
      setIsOpen(false)
      pillRef.current?.focus()
    }

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault()
        closeAndRestoreFocus()
        return
      }

      if (event.key === "ArrowDown") {
        event.preventDefault()
        setFocusedIndex((index) => Math.min(sections.length - 1, index + 1))
        return
      }

      if (event.key === "ArrowUp") {
        event.preventDefault()
        setFocusedIndex((index) => Math.max(0, index - 1))
        return
      }

      if (event.key === "Enter") {
        event.preventDefault()
        const section = sections[focusedIndex]
        if (!section) return
        onJump(section.id)
        closeAndRestoreFocus()
        return
      }

      if (event.key !== "Tab") return

      const focusable = panelRef.current?.querySelectorAll<HTMLElement>(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      )
      if (!focusable || focusable.length === 0) return

      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener("keydown", onKeyDown)
    return () => document.removeEventListener("keydown", onKeyDown)
  }, [focusedIndex, isOpen, onJump, sections])

  if (sections.length === 0 || !activeSection) return null

  function closeOverlay() {
    setIsOpen(false)
    pillRef.current?.focus()
  }

  function toggleOverlay() {
    if (isOpen) {
      closeOverlay()
      return
    }

    setFocusedIndex(activeIndex)
    setIsOpen(true)
  }

  function jumpToSection(id: string) {
    onJump(id)
    closeOverlay()
  }

  return (
    <>
      <div className="sticky top-0 z-[6] -ml-2 mb-6 hidden lg:block">
        <button
          ref={pillRef}
          type="button"
          onClick={toggleOverlay}
          className="inline-flex max-w-full items-center gap-2.5 rounded-full px-3.5 py-2 text-fg transition-colors hover:bg-fg/5 focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg-muted"
          style={{
            fontSize: 12.5,
            background: "rgba(244, 245, 251, 0.04)",
            boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.08)",
          }}
          aria-haspopup="dialog"
          aria-expanded={isOpen}
          aria-controls="study-outline"
        >
          <SectionDot state="active" size="sm" />
          <span
            className="mono text-fg-faint"
            style={{ fontSize: 10.5, letterSpacing: "0.04em" }}
          >
            §{activeIndex + 1} / {sections.length}
          </span>
          <span
            className="h-3 w-px"
            style={{ background: "rgba(244, 245, 251, 0.10)" }}
            aria-hidden
          />
          <span
            className="serif max-w-[17.5rem] truncate text-fg"
            style={{ fontSize: 13, fontWeight: 500 }}
          >
            {activeSection.label}
          </span>
          <span
            className="h-3 w-px"
            style={{ background: "rgba(244, 245, 251, 0.10)" }}
            aria-hidden
          />
          <span
            className="mono text-fg-faint"
            style={{ fontSize: 10.5, letterSpacing: "0.04em" }}
          >
            {pad2(readCount)} / {pad2(sections.length)}
          </span>
          <ChevronDown
            className="size-3 text-fg-faint"
            aria-hidden
          />
          <span
            className="mono ml-1 rounded px-1.5 py-0.5 text-fg-faint"
            style={{
              fontSize: 10,
              background: "rgba(244, 245, 251, 0.06)",
            }}
          >
            O
          </span>
        </button>
      </div>

      {isOpen && (
        <>
          <button
            type="button"
            className="fixed inset-0 z-10 hidden cursor-default bg-bg-deep/60 backdrop-blur-sm animate-in fade-in duration-150 lg:block"
            aria-label="Close outline"
            onClick={closeOverlay}
          />
          <div
            id="study-outline"
            ref={panelRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="study-outline-title"
            className="absolute left-0 top-12 z-20 hidden max-h-[80%] w-[22.5rem] flex-col animate-in fade-in slide-in-from-top-1 duration-150 lg:flex"
          >
            <NebCard padding="14px 16px">
              <div className="mb-3 flex items-center justify-between px-1">
                <div>
                  <Eyebrow as="span" id="study-outline-title">
                    Outline
                  </Eyebrow>
                  <p
                    className="mono mt-1 text-fg-faint"
                    style={{ fontSize: 10.5, letterSpacing: "0.04em" }}
                  >
                    {pad2(readCount)} / {pad2(sections.length)} read
                  </p>
                </div>
                <span
                  className="mono rounded px-2 py-1 text-fg-faint"
                  style={{
                    fontSize: 10,
                    background: "rgba(244, 245, 251, 0.06)",
                  }}
                >
                  esc
                </span>
              </div>

              <nav
                aria-label="Study outline"
                className="flex min-h-0 max-h-[60vh] flex-col gap-0.5 overflow-y-auto"
              >
                {sections.map((section, index) => {
                  const isActive = index === activeIndex
                  const isDone = index < activeIndex
                  const state: "active" | "done" | "upcoming" = isActive
                    ? "active"
                    : isDone
                      ? "done"
                      : "upcoming"

                  return (
                    <button
                      key={section.id}
                      ref={(node) => {
                        rowRefs.current[index] = node
                      }}
                      type="button"
                      onClick={() => jumpToSection(section.id)}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left transition-colors focus:outline-none",
                        isActive
                          ? "text-fg"
                          : isDone
                            ? "text-fg-secondary hover:text-fg"
                            : "text-fg-muted hover:text-fg-secondary",
                      )}
                      style={{
                        fontSize: 13.5,
                        lineHeight: 1.4,
                        background: isActive
                          ? "rgba(244, 245, 251, 0.06)"
                          : "transparent",
                      }}
                    >
                      <span
                        className="mono w-5 shrink-0 text-fg-faint"
                        style={{ fontSize: 10, letterSpacing: "0.04em" }}
                      >
                        §{index + 1}
                      </span>
                      <SectionDot state={state} />
                      <span className="min-w-0 flex-1 truncate">
                        {section.label}
                      </span>
                    </button>
                  )
                })}
              </nav>
            </NebCard>
          </div>
        </>
      )}
    </>
  )
}
