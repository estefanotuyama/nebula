import { useEffect, useState } from "react"
import { useNavigate } from "react-router"
import { ChevronRight } from "lucide-react"

import { Eyebrow, NebCard } from "@/components/atmosphere"
import { listRecentStudies, type StudyListItem } from "@/lib/api"

export function ContinueCard() {
    const navigate = useNavigate()
    const [study, setStudy] = useState<StudyListItem | null>(null)
    const [loaded, setLoaded] = useState(false)

    useEffect(() => {
        let cancelled = false
        listRecentStudies(1)
            .then((items) => {
                if (cancelled) return
                setStudy(items[0] ?? null)
            })
            .catch(() => {
                if (!cancelled) setStudy(null)
            })
            .finally(() => {
                if (!cancelled) setLoaded(true)
            })
        return () => {
            cancelled = true
        }
    }, [])

    if (!loaded || !study) return null

    return (
        <NebCard
            className="cursor-pointer"
            style={{ marginTop: 40 }}
            padding="20px 24px"
        >
            <div
                onClick={() => navigate(`/study/${study.id}`)}
                className="flex items-center gap-5"
            >
                <div className="flex-1 min-w-0">
                    <Eyebrow style={{ marginBottom: 8 }}>
                        Continue studying
                    </Eyebrow>
                    <div
                        className="serif truncate text-fg"
                        style={{ fontSize: 22, letterSpacing: "-0.015em" }}
                    >
                        {study.title ?? "Untitled study"}
                    </div>
                    {study.summary && (
                        <div
                            className="mt-1.5 truncate text-fg-faint"
                            style={{ fontSize: 12.5 }}
                        >
                            {study.summary}
                        </div>
                    )}
                </div>
                <div
                    className="inline-flex shrink-0 items-center gap-2 text-fg-secondary"
                    style={{
                        fontSize: 13,
                        padding: "9px 18px",
                        borderRadius: 999,
                        background:
                            "linear-gradient(145deg,rgba(255,255,255,0.08),rgba(255,255,255,0.03))",
                        backdropFilter: "blur(12px)",
                        WebkitBackdropFilter: "blur(12px)",
                        boxShadow:
                            "inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.07)",
                    }}
                >
                    Resume
                    <ChevronRight className="size-3" strokeWidth={1.75} />
                </div>
            </div>
        </NebCard>
    )
}
