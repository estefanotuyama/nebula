import type { CSSProperties } from "react"
import { cn } from "@/lib/utils"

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
    const baseOp =
        strength === "faint" ? 0.06 : strength === "strong" ? 0.22 : 0.12
    const peakOp =
        strength === "faint" ? 0.10 : strength === "strong" ? 0.30 : 0.18
    const angle = direction === "h" ? "90deg" : "180deg"
    const grad = `linear-gradient(${angle}, transparent, rgba(220,225,255,${baseOp}) 20%, rgba(220,225,255,${peakOp}) 50%, rgba(220,225,255,${baseOp}) 80%, transparent)`

    return (
        <div
            aria-hidden
            className={cn(direction === "h" ? "w-full" : "h-full", className)}
            style={{
                [direction === "h" ? "height" : "width"]: 1,
                background: grad,
                ...style,
            }}
        />
    )
}
