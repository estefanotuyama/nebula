import { useMemo, type CSSProperties } from "react"

type Region = "full" | "sides"

type StarFieldProps = {
    count?: number
    seed?: number
    opacityScale?: number
    region?: Region
    sidesPad?: number
}

type Star = {
    x: number
    y: number
    size: number
    opacity: number
    twinkleDur: number
    twinkleDelay: number
    twinkles: boolean
    tint: string
}

function makeRand(seed: number) {
    let x = seed
    return () => {
        x = (x * 1664525 + 1013904223) >>> 0
        return x / 4294967296
    }
}

export function StarField({
    count = 50,
    seed = 7,
    opacityScale = 1,
    region = "sides",
    sidesPad = 17,
}: StarFieldProps) {
    const stars = useMemo<Star[]>(() => {
        const rand = makeRand(seed)
        const out: Star[] = []
        for (let i = 0; i < count; i++) {
            const r = rand()
            const size = r < 0.85 ? 1 : r < 0.97 ? 1.5 : 2
            const tintRoll = rand()
            const tintTemplate =
                tintRoll < 0.06
                    ? "rgba(255, 220, 190, OPACITY)"
                    : tintRoll < 0.12
                      ? "rgba(200, 220, 255, OPACITY)"
                      : "rgba(255, 255, 255, OPACITY)"
            out.push({
                x: rand() * 100,
                y: rand() * 100,
                size,
                opacity: (0.1 + rand() * 0.22) * opacityScale,
                twinkleDur: 14 + rand() * 22,
                twinkleDelay: -rand() * 30,
                twinkles: rand() > 0.4,
                tint: tintTemplate,
            })
        }
        return out
    }, [count, seed, opacityScale])

    return (
        <div
            aria-hidden
            className="pointer-events-none absolute inset-0 overflow-hidden"
        >
            {stars.map((s, i) => {
                if (
                    region === "sides" &&
                    s.x > sidesPad &&
                    s.x < 100 - sidesPad
                )
                    return null
                const fill = s.tint.replace("OPACITY", String(s.opacity))
                const glow = s.tint.replace(
                    "OPACITY",
                    String(s.opacity * 0.5),
                )
                const style: CSSProperties = {
                    left: `${s.x}%`,
                    top: `${s.y}%`,
                    width: s.size,
                    height: s.size,
                    background: fill,
                    boxShadow:
                        s.size > 1.4 ? `0 0 ${s.size * 1.5}px ${glow}` : undefined,
                    animation: s.twinkles
                        ? `nebStarTwinkle ${s.twinkleDur}s ease-in-out infinite`
                        : undefined,
                    animationDelay: `${s.twinkleDelay}s`,
                }
                return (
                    <span
                        key={i}
                        className="absolute rounded-full"
                        style={style}
                    />
                )
            })}
        </div>
    )
}
