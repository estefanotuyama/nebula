import type { ComponentPropsWithoutRef, CSSProperties, ReactNode } from "react"

import { NebCard } from "@/components/atmosphere"
import { cn } from "@/lib/utils"
import type { StudyCardAccent } from "@/features/study/lib/cardAccents"

const accentCardStyle: CSSProperties = {
  background: "var(--surface)",
  boxShadow: "inset 0 0 0 1px var(--edge-faint)",
  overflow: "hidden",
}

type StudyAccentCardProps = ComponentPropsWithoutRef<"div"> & {
  accent: StudyCardAccent
  children?: ReactNode
  glow?: boolean
  padding?: string | number
}

export function StudyAccentCard({
  accent,
  children,
  className,
  style,
  ...props
}: StudyAccentCardProps) {
  return (
    <NebCard
      {...props}
      data-study-accent={accent}
      className={cn("study-accent-card", className)}
      style={{ ...accentCardStyle, ...style }}
    >
      {children}
    </NebCard>
  )
}

type StudyAccentScopeProps = ComponentPropsWithoutRef<"div"> & {
  accent: StudyCardAccent
  children?: ReactNode
}

export function StudyAccentScope({
  accent,
  children,
  className,
  ...props
}: StudyAccentScopeProps) {
  return (
    <div
      {...props}
      data-study-accent={accent}
      className={cn("study-accent-scope", className)}
    >
      {children}
    </div>
  )
}
