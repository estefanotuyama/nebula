export function formatRelativeTime(input: string | number | Date): string {
    const ts = typeof input === "number" ? input : new Date(input).getTime()
    const diffMs = Date.now() - ts
    const min = Math.floor(diffMs / 60_000)
    if (min < 1) return "Just now"
    if (min < 60) return `${min} min ago`
    const hr = Math.floor(min / 60)
    if (hr < 24) return `${hr}h ago`
    const day = Math.floor(hr / 24)
    if (day === 1) return "Yesterday"
    if (day < 7) return `${day} days ago`
    if (day < 14) return "1 week ago"
    if (day < 30) return `${Math.floor(day / 7)} weeks ago`
    return new Date(ts).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
    })
}
