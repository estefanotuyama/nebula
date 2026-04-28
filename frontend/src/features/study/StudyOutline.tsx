import { useEffect, useMemo, useRef, useState } from "react"
import { Check, ChevronDown } from "lucide-react"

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

function SectionDot({
  active,
  done,
  size = "md",
}: {
  active?: boolean
  done?: boolean
  size?: "sm" | "md"
}) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full",
        size === "sm" ? "size-3" : "size-3.5",
        done
          ? "bg-nebula-primary text-primary-foreground"
          : active
            ? "border border-nebula-primary bg-nebula-violet-bg ring-[3px] ring-nebula-violet-bg"
            : "border border-border bg-transparent",
      )}
      aria-hidden
    >
      {done && (
        <Check
          className={cn(size === "sm" ? "size-2" : "size-2.5")}
          strokeWidth={3}
        />
      )}
      {active && !done && (
        <span className="size-1.5 rounded-full bg-nebula-primary" />
      )}
    </span>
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
  const progress = sections.length > 0 ? (readCount / sections.length) * 100 : 0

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
          className="inline-flex max-w-full items-center gap-2.5 rounded-full border border-border-subtle bg-surface py-2 pr-3.5 pl-3 font-sans text-[12.5px] text-foreground shadow-lg shadow-background/20 transition-colors hover:border-border hover:bg-surface-hover focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-nebula-primary"
          aria-haspopup="dialog"
          aria-expanded={isOpen}
          aria-controls="study-outline"
        >
          <SectionDot active size="sm" />
          <span className="font-mono text-[10.5px] tracking-[0.04em] text-text-muted">
            §{activeIndex + 1} / {sections.length}
          </span>
          <span className="h-3 w-px bg-border-subtle" aria-hidden />
          <span className="max-w-[17.5rem] truncate font-semibold">
            {activeSection.label}
          </span>
          <span className="h-3 w-px bg-border-subtle" aria-hidden />
          <span className="text-[11px] text-text-muted">
            {readCount}/{sections.length} read
          </span>
          <ChevronDown className="size-3 text-text-muted" aria-hidden />
          <span className="ml-1 rounded bg-surface-hover px-1.5 py-0.5 font-mono text-[10px] text-text-muted">
            O
          </span>
        </button>
      </div>

      {isOpen && (
        <>
          <button
            type="button"
            className="absolute inset-0 z-10 hidden cursor-default bg-background/50 backdrop-blur-sm animate-in fade-in duration-150 lg:block"
            aria-label="Close outline"
            onClick={closeOverlay}
          />
          <div
            id="study-outline"
            ref={panelRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="study-outline-title"
            className="absolute left-8 top-14 z-20 hidden max-h-[80%] w-[22.5rem] flex-col rounded-[14px] border border-border bg-surface-subtle p-3.5 shadow-2xl shadow-background/40 animate-in fade-in slide-in-from-top-1 duration-150 lg:flex"
          >
            <div className="flex items-center justify-between px-2 pb-3">
              <div>
                <h2
                  id="study-outline-title"
                  className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-text-muted"
                >
                  Outline
                </h2>
                <p className="mt-0.5 text-[11.5px] text-text-muted">
                  {readCount} of {sections.length} read
                </p>
              </div>
              <span className="rounded-md bg-surface-hover px-2 py-1 font-mono text-[10px] text-text-muted">
                esc
              </span>
            </div>

            <div className="mx-2 mb-3 h-[3px] overflow-hidden rounded-full bg-border">
              <div
                className="h-full bg-nebula-primary transition-[width] duration-150"
                style={{ width: `${progress}%` }}
                aria-hidden
              />
            </div>

            <nav
              aria-label="Study outline"
              className="flex min-h-0 flex-col gap-0.5 overflow-y-auto"
            >
              {sections.map((section, index) => {
                const isActive = index === activeIndex
                const isDone = index < activeIndex

                return (
                  <button
                    key={section.id}
                    ref={(node) => {
                      rowRefs.current[index] = node
                    }}
                    type="button"
                    onClick={() => jumpToSection(section.id)}
                    className={cn(
                      "flex w-full items-start gap-3 rounded-lg px-2.5 py-2.5 text-left text-[13.5px] leading-[1.4] transition-colors focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-nebula-primary",
                      isActive
                        ? "bg-nebula-violet-bg font-semibold text-foreground"
                        : isDone
                          ? "font-normal text-text-secondary hover:bg-surface-hover"
                          : "font-normal text-text-muted hover:bg-surface-hover",
                    )}
                  >
                    <span className="mt-1 w-4 shrink-0 font-mono text-[10px] text-text-muted">
                      §{index + 1}
                    </span>
                    <span className="mt-0.5">
                      <SectionDot done={isDone} active={isActive} />
                    </span>
                    <span className="min-w-0 flex-1">{section.label}</span>
                  </button>
                )
              })}
            </nav>
          </div>
        </>
      )}
    </>
  )
}
