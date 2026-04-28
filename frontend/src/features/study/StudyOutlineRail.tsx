import { LumDivider, Eyebrow } from "@/components/atmosphere"
import type { TocSection } from "@/features/study/toc"
import { cn } from "@/lib/utils"

interface StudyOutlineRailProps {
    sections: TocSection[]
    activeId: string | null
    backLabel: string
    onBack: () => void
    onJump: (id: string) => void
}

function pad2(n: number) {
    return n.toString().padStart(2, "0")
}

function SectionDot({
    state,
}: {
    state: "active" | "done" | "upcoming"
}) {
    const background =
        state === "active" || state === "done"
            ? "rgba(244, 245, 251, 0.95)"
            : "rgba(244, 245, 251, 0.18)"
    const boxShadow =
        state === "active" ? "0 0 10px rgba(244, 245, 251, 0.55)" : "none"

    return (
        <span
            aria-hidden
            className="rounded-full"
            style={{
                width: 5,
                height: 5,
                background,
                boxShadow,
            }}
        />
    )
}

export function StudyOutlineRail({
    sections,
    activeId,
    backLabel,
    onBack,
    onJump,
}: StudyOutlineRailProps) {
    const activeIndex = (() => {
        if (!activeId) return 0
        const idx = sections.findIndex((s) => s.id === activeId)
        return idx >= 0 ? idx : 0
    })()

    return (
        <aside className="relative hidden h-full min-h-0 px-[22px] py-11 lg:flex lg:flex-col">
            <div className="absolute right-0 top-[10%] bottom-[10%]">
                <LumDivider direction="v" strength="faint" />
            </div>

            <button
                type="button"
                onClick={onBack}
                className="mb-9 self-start text-left text-fg-muted transition-colors hover:text-fg"
                style={{ fontSize: 12.5 }}
            >
                ← {backLabel}
            </button>

            <Eyebrow className="mb-4">Outline</Eyebrow>

            <nav
                aria-label="Study outline"
                className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto"
            >
                {sections.map((section, index) => {
                    const isActive = index === activeIndex
                    const isDone = index < activeIndex
                    const state: "active" | "done" | "upcoming" = isActive
                        ? "active"
                        : isDone
                          ? "done"
                          : "upcoming"

                    return (
                        <button
                            key={section.id}
                            type="button"
                            onClick={() => onJump(section.id)}
                            className={cn(
                                "flex items-center gap-2.5 py-1.5 text-left transition-colors focus:outline-none focus-visible:text-fg",
                                isActive
                                    ? "text-fg font-medium"
                                    : isDone
                                      ? "text-fg-secondary hover:text-fg"
                                      : "text-fg-muted hover:text-fg-secondary",
                            )}
                            style={{ fontSize: 12.5 }}
                        >
                            <SectionDot state={state} />
                            <span className="truncate">{section.label}</span>
                        </button>
                    )
                })}
            </nav>

            {sections.length > 0 && (
                <div className="pt-6">
                    <Eyebrow className="mono">
                        {`${pad2(activeIndex + 1)} / ${pad2(sections.length)}`}
                    </Eyebrow>
                </div>
            )}
        </aside>
    )
}
