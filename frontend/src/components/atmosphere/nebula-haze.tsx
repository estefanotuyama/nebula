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
                    background: `radial-gradient(circle at center, rgba(200, 200, 200, ${0.06 * k}), transparent 70%)`,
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
                    background: `radial-gradient(circle at center, rgba(210, 210, 210, ${0.04 * k}), transparent 65%)`,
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
                    background: `radial-gradient(ellipse at center, rgba(220, 220, 220, ${0.03 * k}), transparent 60%)`,
                    animation: "nebDrift3 130s ease-in-out infinite",
                    filter: "blur(20px)",
                }}
            />
            <div
                style={{
                    position: "absolute",
                    inset: 0,
                    background: `radial-gradient(ellipse 120% 80% at 50% 110%, rgba(30, 30, 30, ${0.30 * k}), transparent 70%)`,
                }}
            />
        </div>
    )
}
