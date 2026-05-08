import type { CSSProperties, ReactNode } from "react"
import { cn } from "@/lib/utils"

type NebCardProps = {
    children?: ReactNode
    glow?: boolean
    padding?: string | number
    className?: string
    style?: CSSProperties
}

const BG = `linear-gradient(145deg, rgba(255, 255, 255, 0.065) 0%, rgba(255, 255, 255, 0.025) 55%, rgba(255, 255, 255, 0.012) 100%)`

export function NebCard({
    children,
    glow = true,
    padding = "20px 24px",
    className,
    style,
}: NebCardProps) {
    const boxShadow = glow
        ? [
              "inset 0 1px 0 rgba(255, 255, 255, 0.14)",  /* subtle top specular */
              "inset 0 0 0 1px rgba(255, 255, 255, 0.05)", /* outer rim */
              "0 30px 80px -40px rgba(0, 0, 0, 0.5)",
          ].join(", ")
        : "inset 0 1px 0 rgba(255, 255, 255, 0.14), inset 0 0 0 1px rgba(255, 255, 255, 0.05)"
    return (
        <div
            className={cn("relative rounded-lg", className)}
            style={{
                borderRadius: 14,
                padding,
                background: BG,
                backdropFilter: "blur(24px) saturate(180%)",
                WebkitBackdropFilter: "blur(24px) saturate(180%)",
                boxShadow,
                ...style,
            }}
        >
            {children}
        </div>
    )
}
