import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

/* v4 reskin: same API (active?, as, onClick, ...). Glass/backdrop-blur removed.
   Active state uses a solid lifted surface; no luminous inset borders. */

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
    const styleObj: CSSProperties = {
        borderRadius: 999,
        padding: "6px 14px",
        fontSize: 12.5,
        background: active ? "var(--surface-2)" : "var(--surface)",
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
                    "inline-flex items-center gap-1.5 transition-colors hover:bg-surface-2",
                    "outline-none focus-visible:ring-2 focus-visible:ring-brand-line",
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
