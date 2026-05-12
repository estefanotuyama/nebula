import type { ButtonHTMLAttributes, ReactNode } from "react"
import { cn } from "@/lib/utils"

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
    const background = primary
        ? "linear-gradient(145deg, rgba(255,255,255,0.14) 0%, rgba(255,255,255,0.06) 100%)"
        : "linear-gradient(145deg, rgba(255,255,255,0.07) 0%, rgba(255,255,255,0.02) 100%)"
    const boxShadow = primary
        ? "inset 0 1.5px 0 rgba(255,255,255,0.28), inset 0 0 0 1px rgba(255,255,255,0.12)"
        : "inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.07)"
    return (
        <button
            className={cn(
                "inline-flex items-center justify-center gap-1.5 rounded-full px-5 py-2 text-[13px] font-medium text-fg transition-[transform,box-shadow] hover:translate-y-[-1px] active:translate-y-0 disabled:opacity-50",
                className,
            )}
            style={{
                background,
                backdropFilter: "blur(16px)",
                WebkitBackdropFilter: "blur(16px)",
                boxShadow,
                fontFamily: "var(--font-ui)",
                ...style,
            }}
            {...rest}
        >
            {children}
        </button>
    )
}
