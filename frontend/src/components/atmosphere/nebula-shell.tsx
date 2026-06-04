import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

/* v4 reskin: same API as before, but the gradient backdrop + haze + stars are
   gone. Page background is now a flat true-black surface. */

type Stars = "full" | "sides" | "none"

type NebulaShellProps = {
    children: ReactNode
    stars?: Stars            // accepted but ignored (no star-field in v4)
    starCount?: number       // ignored
    starSeed?: number        // ignored
    hazeIntensity?: number   // ignored
    className?: string
    style?: CSSProperties
}

export function NebulaShell({
    children,
    className,
    style,
}: NebulaShellProps) {
    return (
        <div
            className={cn(
                "relative min-h-dvh w-full overflow-hidden text-fg",
                className,
            )}
            style={{
                background: "var(--bg-deep)",
                fontFamily: "var(--font-ui)",
                ...style,
            }}
        >
            <div className="relative z-[1] flex min-h-dvh flex-col">
                {children}
            </div>
        </div>
    )
}
