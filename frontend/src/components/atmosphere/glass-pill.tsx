import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

interface GlassPillProps {
    active?: boolean
    children?: ReactNode
    className?: string
    style?: CSSProperties
    onClick?: () => void
    as?: "div" | "button"
    title?: string
}

export function GlassPill({
    active = false,
    children,
    className,
    style,
    onClick,
    as = "div",
    title,
}: GlassPillProps) {
    const background = active
        ? "rgba(255,255,255,0.10)"
        : "linear-gradient(145deg, rgba(255,255,255,0.06), rgba(255,255,255,0.02))"
    const boxShadow = active
        ? "inset 0 1px 0 rgba(255,255,255,0.22), inset 0 0 0 1px rgba(255,255,255,0.14)"
        : "inset 0 1px 0 rgba(255,255,255,0.12), inset 0 0 0 1px rgba(255,255,255,0.06)"
    const styleObj: CSSProperties = {
        borderRadius: 999,
        padding: "6px 14px",
        fontSize: 12.5,
        background,
        backdropFilter: "blur(12px)",
        WebkitBackdropFilter: "blur(12px)",
        boxShadow,
        color: active ? "var(--fg)" : "var(--fg-secondary)",
        ...style,
    }
    if (as === "button") {
        return (
            <button
                type="button"
                title={title}
                onClick={onClick}
                className={cn(
                    "inline-flex items-center gap-1.5 transition-colors",
                    className,
                )}
                style={styleObj}
            >
                {children}
            </button>
        )
    }
    return (
        <div
            onClick={onClick}
            title={title}
            className={cn("inline-flex items-center gap-1.5", className)}
            style={styleObj}
        >
            {children}
        </div>
    )
}
