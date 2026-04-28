type NebulaHazeProps = {
    intensity?: number
}

export function NebulaHaze({ intensity = 1 }: NebulaHazeProps) {
    const k = intensity
    return (
        <div
            aria-hidden
            className="pointer-events-none absolute inset-0 overflow-hidden"
        >
            <div
                style={{
                    position: "absolute",
                    left: "-20%",
                    top: "-30%",
                    width: "70%",
                    height: "80%",
                    background: `radial-gradient(circle at center, rgba(120, 140, 220, ${0.10 * k}), transparent 70%)`,
                    animation: "nebDrift1 90s ease-in-out infinite",
                    filter: "blur(20px)",
                }}
            />
            <div
                style={{
                    position: "absolute",
                    right: "-15%",
                    bottom: "-25%",
                    width: "65%",
                    height: "75%",
                    background: `radial-gradient(circle at center, rgba(220, 150, 160, ${0.07 * k}), transparent 65%)`,
                    animation: "nebDrift2 110s ease-in-out infinite",
                    filter: "blur(20px)",
                }}
            />
            <div
                style={{
                    position: "absolute",
                    left: "30%",
                    top: "-10%",
                    width: "50%",
                    height: "55%",
                    background: `radial-gradient(ellipse at center, rgba(140, 200, 220, ${0.05 * k}), transparent 60%)`,
                    animation: "nebDrift3 130s ease-in-out infinite",
                    filter: "blur(20px)",
                }}
            />
            <div
                style={{
                    position: "absolute",
                    inset: 0,
                    background: `radial-gradient(ellipse 120% 80% at 50% 110%, rgba(50, 40, 90, ${0.20 * k}), transparent 70%)`,
                }}
            />
        </div>
    )
}
