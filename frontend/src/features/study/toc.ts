import { useEffect, useState } from "react"

// Section derived from the flat blocks array.
// We collect every heading block (level 1 & 2) as an anchor in the rail.
export interface TocSection {
  id: string
  label: string
  level: 1 | 2
}

// Walk the blocks once, pull out heading blocks, attach a stable id.
// Headings without a model-provided id fall back to "section-<i>" matching
// the same id we assign in <section> wrappers below — see StudyReader.
export function deriveToc(
  blocks: { type: string; id?: string; level?: 1 | 2 | 3 | "1" | "2" | "3"; text?: string }[],
): TocSection[] {
  const out: TocSection[] = []
  blocks.forEach((b, i) => {
    if (b.type !== "heading") return
    const lvl = Number(b.level ?? 1)
    if (lvl !== 1 && lvl !== 2) return
    out.push({
      id: b.id ?? `section-${i}`,
      label: b.text ?? "Untitled",
      level: lvl as 1 | 2,
    })
  })
  return out
}

// Track which TOC section is currently most "in view" while scrolling the
// reading column. We pick the first section whose top is above a 30% line
// from the top of the viewport — that mirrors how a reader's eye lands on
// a heading once they've scrolled it past the first third.
export function useActiveSection(sectionIds: string[], scrollEl: HTMLElement | null) {
  const [activeId, setActiveId] = useState<string | null>(sectionIds[0] ?? null)

  useEffect(() => {
    if (!scrollEl || sectionIds.length === 0) return

    function update() {
      const el = scrollEl
      if (!el) return
      const triggerY = el.getBoundingClientRect().top + el.clientHeight * 0.3

      let candidate: string | null = sectionIds[0] ?? null
      for (const id of sectionIds) {
        const node = document.getElementById(id)
        if (!node) continue
        const top = node.getBoundingClientRect().top
        if (top <= triggerY) candidate = id
        else break
      }
      setActiveId(candidate)
    }

    update()
    scrollEl.addEventListener("scroll", update, { passive: true })
    window.addEventListener("resize", update)
    return () => {
      scrollEl.removeEventListener("scroll", update)
      window.removeEventListener("resize", update)
    }
  }, [scrollEl, sectionIds])

  return activeId
}
