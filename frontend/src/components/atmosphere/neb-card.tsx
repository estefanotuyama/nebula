import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

/* v4 reskin: same API (glow?, padding, ...). Glass/backdrop-blur removed.
   Card is now a flat SOLID surface that reads by elevation, no border.
   `glow` keeps a subtle drop shadow for genuinely-floating cards (modals);
   most in-page cards should pass glow={false}. */

type NebCardProps = {
    children?: ReactNode
    glow?: boolean
    padding?: string | number
    className?: string
    style?: CSSProperties
}

export function NebCard({
    children,
    glow = false,
    padding = "20px 24px",
    className,
    style,
}: NebCardProps) {
    return (
        <div
            className={cn("relative", className)}
            style={{
                borderRadius: "var(--r-3)",
                padding,
                background: "var(--surface)",
                boxShadow: glow ? "var(--shadow-card)" : undefined,
                ...style,
            }}
        >
            {children}
        </div>
    )
}
