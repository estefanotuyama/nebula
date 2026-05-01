import { NavLink } from "react-router"
import { LumDivider } from "@/components/atmosphere"
import { cn } from "@/lib/utils"

interface NavItemProps {
    label: string
    to?: string
    active?: boolean
    muted?: boolean
    onClick?: () => void
}

function NavItem({ label, to, active, muted, onClick }: NavItemProps) {
    const inner = (
        <span
            className={cn(
                "flex items-center gap-2.5 py-1.5 text-[13px] transition-colors",
                active
                    ? "text-fg font-medium"
                    : muted
                      ? "text-fg-muted"
                      : "text-fg-secondary",
            )}
        >
            <span
                className="rounded-full"
                style={{
                    width: 5,
                    height: 5,
                    background: active
                        ? "rgba(244, 245, 251, 0.95)"
                        : "rgba(244, 245, 251, 0.18)",
                    boxShadow: active
                        ? "0 0 10px rgba(244, 245, 251, 0.55)"
                        : "none",
                }}
            />
            {label}
        </span>
    )
    if (to) {
        return (
            <NavLink to={to} onClick={onClick}>
                {inner}
            </NavLink>
        )
    }
    return (
        <button type="button" onClick={onClick} className="text-left">
            {inner}
        </button>
    )
}

interface LibraryNavProps {
    activeRoute: "library" | "settings"
    userName?: string
    plan?: string
    onLibraryClick?: () => void
}

export function LibraryNav({
    activeRoute,
    userName = "Estéfano",
    plan = "Free plan",
    onLibraryClick,
}: LibraryNavProps) {
    const initial = userName.charAt(0).toUpperCase()
    return (
        <aside className="relative px-[22px] py-11">
            <div className="absolute right-0 top-[10%] bottom-[10%]">
                <LumDivider direction="v" strength="faint" />
            </div>
            <div
                className="serif mb-9 text-fg"
                style={{ fontSize: 22, letterSpacing: "-0.02em" }}
            >
                Nebula
            </div>
            <nav className="flex flex-col gap-0.5">
                <NavItem
                    label="Library"
                    to="/library"
                    active={activeRoute === "library"}
                    onClick={onLibraryClick}
                />
                <NavItem
                    label="Settings"
                    to="/settings"
                    active={activeRoute === "settings"}
                />
            </nav>

            <div
                className="absolute left-[22px] right-[22px] bottom-7 text-fg-faint"
                style={{ fontSize: 12 }}
            >
                <div className="flex items-center gap-2.5">
                    <span
                        className="flex size-[26px] items-center justify-center rounded-full text-fg-secondary"
                        style={{
                            background: "rgba(255, 255, 255, 0.08)",
                            fontSize: 11,
                        }}
                    >
                        {initial}
                    </span>
                    <div>
                        <div
                            className="text-fg-secondary"
                            style={{ fontSize: 12.5 }}
                        >
                            {userName}
                        </div>
                        <div
                            className="text-fg-faint"
                            style={{ fontSize: 10.5 }}
                        >
                            {plan}
                        </div>
                    </div>
                </div>
            </div>
        </aside>
    )
}
