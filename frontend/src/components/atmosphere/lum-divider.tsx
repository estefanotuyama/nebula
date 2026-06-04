import type { CSSProperties } from "react"
import { cn } from "@/lib/utils"

/* v4 reskin: same API (direction, strength). Luminous gradient replaced with a
   flat 1px hairline using the edge tokens. */

type Direction = "h" | "v"
type Strength = "faint" | "normal" | "strong"

type LumDividerProps = {
    direction?: Direction
    strength?: Strength
    className?: string
    style?: CSSProperties
}

export function LumDivider({
    direction = "h",
    strength = "normal",
    className,
    style,
}: LumDividerProps) {
    const color =
        strength === "faint"
            ? "var(--edge-faint)"
            : strength === "strong"
              ? "var(--edge-strong)"
              : "var(--edge)"

    return (
        <div
            aria-hidden
            className={cn(direction === "h" ? "w-full" : "h-full", className)}
            style={{
                [direction === "h" ? "height" : "width"]: 1,
                background: color,
                ...style,
            }}
        />
    )
}
