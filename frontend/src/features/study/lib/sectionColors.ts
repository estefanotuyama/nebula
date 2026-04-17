export type NebulaColor =
  | "green"
  | "amber"
  | "red"
  | "cyan"
  | "neutral"
  | "purple"
  | "teal"
  | "rose"
  | "indigo"

export const sectionColorMap: Record<
  NebulaColor,
  { border: string; borderLeft: string; borderTop: string; text: string; bg: string }
> = {
  green: { border: "border-nebula-green", borderLeft: "border-l-nebula-green", borderTop: "border-t-nebula-green", text: "text-nebula-green", bg: "bg-nebula-green-bg" },
  amber: { border: "border-nebula-amber", borderLeft: "border-l-nebula-amber", borderTop: "border-t-nebula-amber", text: "text-nebula-amber", bg: "bg-nebula-amber-bg" },
  red: { border: "border-nebula-red", borderLeft: "border-l-nebula-red", borderTop: "border-t-nebula-red", text: "text-nebula-red", bg: "bg-nebula-red-bg" },
  cyan: { border: "border-nebula-cyan", borderLeft: "border-l-nebula-cyan", borderTop: "border-t-nebula-cyan", text: "text-nebula-cyan", bg: "bg-nebula-cyan-bg" },
  neutral: { border: "border-nebula-neutral", borderLeft: "border-l-nebula-neutral", borderTop: "border-t-nebula-neutral", text: "text-nebula-neutral", bg: "bg-nebula-neutral-bg" },
  purple: { border: "border-nebula-purple", borderLeft: "border-l-nebula-purple", borderTop: "border-t-nebula-purple", text: "text-nebula-purple", bg: "bg-nebula-purple-bg" },
  teal: { border: "border-nebula-teal", borderLeft: "border-l-nebula-teal", borderTop: "border-t-nebula-teal", text: "text-nebula-teal", bg: "bg-nebula-teal-bg" },
  rose: { border: "border-nebula-rose", borderLeft: "border-l-nebula-rose", borderTop: "border-t-nebula-rose", text: "text-nebula-rose", bg: "bg-nebula-rose-bg" },
  indigo: { border: "border-nebula-indigo", borderLeft: "border-l-nebula-indigo", borderTop: "border-t-nebula-indigo", text: "text-nebula-indigo", bg: "bg-nebula-indigo-bg" },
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
