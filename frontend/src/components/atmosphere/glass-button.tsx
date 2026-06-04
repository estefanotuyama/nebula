import type { ButtonHTMLAttributes, ReactNode } from "react"
import { cn } from "@/lib/utils"

/* v4 reskin: same API (primary?, all button props). Glass/backdrop-blur removed
   in favour of flat solid surfaces. Primary stays neutral (the brand-blue accent
   is reserved for focus/active/links, not primary CTAs). */

interface GlassButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
    primary?: boolean
    children?: ReactNode
}

export function GlassButton({
    primary = false,
    className,
    children,
    style,
    ...rest
}: GlassButtonProps) {
    return (
        <button
            className={cn(
                "inline-flex items-center justify-center gap-1.5 rounded-full px-5 py-2 text-[13px] font-medium text-fg transition-colors",
                "outline-none focus-visible:ring-2 focus-visible:ring-brand-line",
                "disabled:opacity-50",
                primary
                    ? "bg-surface-2 hover:bg-surface-3"
                    : "bg-transparent hover:bg-surface",
                className,
            )}
            style={{
                fontFamily: "var(--font-ui)",
                boxShadow: primary ? undefined : "inset 0 0 0 1px var(--edge)",
                ...style,
            }}
            {...rest}
        >
            {children}
        </button>
    )
}
