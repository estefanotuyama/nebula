import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

type NebCardProps = {
    children: ReactNode
    glow?: boolean
    padding?: string | number
    className?: string
    style?: CSSProperties
}

const BG = `
    radial-gradient(120% 120% at 0% 0%, rgba(255,255,255,0.025), transparent 50%),
    rgba(255, 255, 255, 0.02)
`.trim()

export function NebCard({
    children,
    glow = true,
    padding = "20px 24px",
    className,
    style,
}: NebCardProps) {
    const boxShadow = glow
        ? "inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 30px 80px -40px rgba(0, 0, 0, 0.6)"
        : "inset 0 0 0 1px rgba(255, 255, 255, 0.06)"
    return (
        <div
            className={cn("relative rounded-lg", className)}
            style={{
                borderRadius: 14,
                padding,
                background: BG,
                boxShadow,
                ...style,
            }}
        >
            {children}
        </div>
    )
}
