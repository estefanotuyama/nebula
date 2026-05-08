import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

type EyebrowProps = {
    children: ReactNode
    as?: "div" | "span" | "p"
    className?: string
    id?: string
    style?: CSSProperties
}

export function Eyebrow({
    children,
    as: Tag = "div",
    className,
    id,
    style,
}: EyebrowProps) {
    return (
        <Tag
            id={id}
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
