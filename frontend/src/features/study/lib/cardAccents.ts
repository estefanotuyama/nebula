import type { NebulaColor } from "./sectionColors"

export type StudyCardAccent =
  | "mint"
  | "apricot"
  | "periwinkle"
  | "lilac"
  | "rose"
  | "gold"
  | "cyan"

export const comparisonAccentCycle: StudyCardAccent[] = [
  "periwinkle",
  "mint",
  "gold",
  "lilac",
]

const calloutAccentMap = {
  definition: "periwinkle",
  info: "periwinkle",
  tip: "mint",
  warning: "apricot",
  example: "gold",
} satisfies Record<string, StudyCardAccent>

const blockAccentMap = {
  key_points: "gold",
  quiz: "mint",
  formula: "lilac",
  code: "cyan",
  interactive: "periwinkle",
  analogy: "lilac",
  worked_example: "gold",
  misconception: "rose",
  predict_reveal: "mint",
  image_ref: "periwinkle",
  diagram_detail: "periwinkle",
} satisfies Record<string, StudyCardAccent>

const sectionAccentMap = {
  emerald: "mint",
  amber: "gold",
  rose: "rose",
  cyan: "cyan",
  violet: "lilac",
  slate: "periwinkle",
} satisfies Record<NebulaColor, StudyCardAccent>

export function getCalloutAccent(
  variant: keyof typeof calloutAccentMap,
): StudyCardAccent {
  return calloutAccentMap[variant]
}

export function getBlockAccent(
  type: keyof typeof blockAccentMap,
): StudyCardAccent {
  return blockAccentMap[type]
}

export function getComparisonAccent(index: number): StudyCardAccent {
  return comparisonAccentCycle[index % comparisonAccentCycle.length]
}

export function sectionColorToStudyAccent(
  sectionColor: NebulaColor | undefined,
): StudyCardAccent | undefined {
  return sectionColor ? sectionAccentMap[sectionColor] : undefined
}
