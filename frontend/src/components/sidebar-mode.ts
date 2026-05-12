import { useCallback, useEffect, useState } from "react"

export type SidebarMode = "expanded" | "icon"

const STORAGE_KEY = "nebula:sidebar-mode"

function readMode(): SidebarMode {
    if (typeof window === "undefined") return "expanded"
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (raw === "icon" || raw === "expanded") return raw
    return "expanded"
}

export function sidebarWidth(mode: SidebarMode): number {
    if (mode === "icon") return 56
    return 200
}

export function useSidebarMode(): [SidebarMode, () => void] {
    const [mode, setMode] = useState<SidebarMode>(() => readMode())

    useEffect(() => {
        if (typeof window === "undefined") return
        window.localStorage.setItem(STORAGE_KEY, mode)
    }, [mode])

    const toggle = useCallback(() => {
        setMode((prev) => (prev === "expanded" ? "icon" : "expanded"))
    }, [])

    return [mode, toggle]
}
