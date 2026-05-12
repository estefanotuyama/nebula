import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

type NebCardProps = {
    children?: ReactNode
    glow?: boolean
    padding?: string | number
    className?: string
    style?: CSSProperties
}

const BG = `linear-gradient(145deg, rgba(255, 255, 255, 0.08) 0%, rgba(255, 255, 255, 0.03) 55%, rgba(255, 255, 255, 0.01) 100%)`

export function NebCard({
    children,
    glow = true,
    padding = "20px 24px",
    className,
    style,
}: NebCardProps) {
    const shadows = [
        "inset 0 1px 0 rgba(255, 255, 255, 0.18)",
        "inset 0 0 0 1px rgba(255, 255, 255, 0.06)",
    ]
    if (glow) shadows.push("0 30px 80px -40px rgba(0, 0, 0, 0.55)")

    return (
        <div
            className={cn("relative", className)}
            style={{
                borderRadius: 14,
                padding,
                background: BG,
                backdropFilter: "blur(24px) saturate(180%)",
                WebkitBackdropFilter: "blur(24px) saturate(180%)",
                boxShadow: shadows.join(", "),
                ...style,
            }}
        >
            {children}
        </div>
    )
}
