import { Eyebrow, LumDivider } from "@/components/atmosphere"

const SUGGESTED = [
    "Quiz me on something I'm forgetting",
    "Compare two topics from my library",
    "What should I review next?",
]

export function LibraryTutorRail() {
    return (
        <aside className="relative px-6 py-11">
            <div className="absolute left-0 top-[10%] bottom-[10%]">
                <LumDivider direction="v" strength="faint" />
            </div>

            <Eyebrow>Tutor</Eyebrow>
            <p
                className="serif mt-3.5 italic text-fg-secondary"
                style={{ fontSize: 16, lineHeight: 1.55 }}
            >
                Ask me anything from anywhere in your library.
            </p>

            <div className="h-8" />
            <Eyebrow>Suggested</Eyebrow>
            <div className="mt-3.5 flex flex-col gap-3.5">
                {SUGGESTED.map((q) => (
                    <div
                        key={q}
                        className="text-fg-secondary"
                        style={{
                            fontSize: 13,
                            lineHeight: 1.5,
                            paddingBottom: 14,
                            borderBottom:
                                "1px solid rgba(244, 245, 251, 0.06)",
                        }}
                    >
                        {q}
                    </div>
                ))}
            </div>

            <div
                className="absolute left-6 right-6 bottom-9 italic text-fg-faint"
                style={{
                    fontSize: 13,
                    paddingTop: 12,
                    borderTop: "1px solid rgba(244, 245, 251, 0.10)",
                }}
            >
                Ask anything…
            </div>
        </aside>
    )
}
