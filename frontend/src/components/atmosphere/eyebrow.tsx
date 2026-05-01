import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

type EyebrowProps = {
    children: ReactNode
    as?: "div" | "span" | "p"
    className?: string
    style?: CSSProperties
}

export function Eyebrow({
    children,
    as: Tag = "div",
    className,
    style,
}: EyebrowProps) {
    return (
        <Tag
            className={cn(
                "uppercase text-fg-faint",
                className,
            )}
            style={{
                fontSize: 10,
                letterSpacing: "var(--ls-eyebrow)",
                fontFamily: "var(--font-ui)",
                ...style,
            }}
        >
            {children}
        </Tag>
    )
}
