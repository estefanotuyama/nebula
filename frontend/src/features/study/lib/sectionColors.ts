export type NebulaColor =
  | "emerald"
  | "amber"
  | "rose"
  | "cyan"
  | "violet"
  | "slate"

export const sectionColorMap: Record<
  NebulaColor,
  { border: string; borderLeft: string; borderTop: string; text: string; bg: string }
> = {
  emerald: { border: "border-nebula-emerald", borderLeft: "border-l-nebula-emerald", borderTop: "border-t-nebula-emerald", text: "text-nebula-emerald", bg: "bg-nebula-emerald-bg" },
  amber: { border: "border-nebula-amber", borderLeft: "border-l-nebula-amber", borderTop: "border-t-nebula-amber", text: "text-nebula-amber", bg: "bg-nebula-amber-bg" },
  rose: { border: "border-nebula-rose", borderLeft: "border-l-nebula-rose", borderTop: "border-t-nebula-rose", text: "text-nebula-rose", bg: "bg-nebula-rose-bg" },
  cyan: { border: "border-nebula-cyan", borderLeft: "border-l-nebula-cyan", borderTop: "border-t-nebula-cyan", text: "text-nebula-cyan", bg: "bg-nebula-cyan-bg" },
  violet: { border: "border-nebula-violet", borderLeft: "border-l-nebula-violet", borderTop: "border-t-nebula-violet", text: "text-nebula-violet", bg: "bg-nebula-violet-bg" },
  slate: { border: "border-nebula-slate", borderLeft: "border-l-nebula-slate", borderTop: "border-t-nebula-slate", text: "text-nebula-slate", bg: "bg-nebula-slate-bg" },
}

export function deriveSectionColors(
  blocks: { type: string; color?: string | null; level?: string | number }[],
): (NebulaColor | null)[] {
  const result: (NebulaColor | null)[] = []
  let currentColor: NebulaColor | null = null

  for (const block of blocks) {
    if (block.type === "heading") {
      const level = String(block.level)
      if ((level === "1" || level === "2") && block.color && block.color in sectionColorMap) {
        currentColor = block.color as NebulaColor
      }
    }
    result.push(currentColor)
  }

  return result
}
