import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"
import { NebulaHaze } from "./nebula-haze"
import { StarField } from "./star-field"

type Stars = "full" | "sides" | "none"

type NebulaShellProps = {
    children: ReactNode
    stars?: Stars
    starCount?: number
    starSeed?: number
    hazeIntensity?: number
    className?: string
    style?: CSSProperties
}

export function NebulaShell({
    children,
    stars = "sides",
    starCount,
    starSeed,
    hazeIntensity = 1,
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
                background:
                    "radial-gradient(ellipse at 50% -20%, oklch(0.25 0.012 265), var(--bg-deep) 75%)",
                fontFamily: "var(--font-ui)",
                ...style,
            }}
        >
            <NebulaHaze intensity={hazeIntensity} />
            {stars !== "none" && (
                <StarField
                    count={starCount ?? (stars === "sides" ? 50 : 28)}
                    region={stars === "sides" ? "sides" : "full"}
                    seed={starSeed}
                />
            )}
            <div className="relative z-[1] flex min-h-dvh flex-col">
                {children}
            </div>
        </div>
    )
}
