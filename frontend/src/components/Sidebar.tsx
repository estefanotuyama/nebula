import { NavLink } from "react-router"
import { Library, PanelLeft, PanelRight, Settings } from "lucide-react"

import { LumDivider } from "@/components/atmosphere"
import { sidebarWidth, useSidebarMode } from "@/components/sidebar-mode"
import { cn } from "@/lib/utils"

interface SidebarProps {
    active: "library" | "settings"
    userName?: string
    plan?: string
    onLibraryClick?: () => void
}

interface NavItemProps {
    to: string
    label: string
    icon: React.ReactNode
    active: boolean
    expanded: boolean
    onClick?: () => void
}

function NavItem({ to, label, icon, active, expanded, onClick }: NavItemProps) {
    return (
        <NavLink
            to={to}
            onClick={onClick}
            title={expanded ? undefined : label}
            aria-label={label}
            className={cn(
                "flex items-center gap-2.5 rounded-md text-[13px] transition-colors",
                expanded ? "px-2.5 py-2 w-full" : "justify-center size-9",
                active ? "text-fg font-medium" : "text-fg-secondary hover:text-fg",
            )}
            style={
                active
                    ? {
                          background: "rgba(244, 245, 251, 0.06)",
                          boxShadow:
                              "inset 0 0 0 1px rgba(244, 245, 251, 0.10)",
                      }
                    : undefined
            }
        >
            <span className="flex shrink-0 items-center justify-center">
                {icon}
            </span>
            {expanded && <span className="truncate">{label}</span>}
        </NavLink>
    )
}

export function Sidebar({
    active,
    userName = "Estéfano",
    plan = "Free plan",
    onLibraryClick,
}: SidebarProps) {
    const [mode, toggle] = useSidebarMode()
    const width = sidebarWidth(mode)
    const expanded = mode === "expanded"
    const initial = userName.charAt(0).toUpperCase()

    return (
        <aside
            className={cn(
                "relative flex h-full shrink-0 flex-col overflow-hidden",
                expanded ? "px-[18px] pt-5 pb-6 items-stretch" : "py-3 items-center",
            )}
            style={{
                width,
                transition:
                    "width 280ms cubic-bezier(0.32, 0.72, 0, 1), padding 280ms cubic-bezier(0.32, 0.72, 0, 1)",
            }}
        >
            {/* right luminous edge */}
            <div className="absolute right-0 top-[10%] bottom-[10%]">
                <LumDivider direction="v" strength="faint" />
            </div>

            {/* top: toggle + wordmark */}
            <div
                className={cn(
                    "flex items-center",
                    expanded
                        ? "justify-between mb-5 w-full"
                        : "justify-center mb-3.5",
                )}
            >
                {expanded && (
                    <span
                        className="serif whitespace-nowrap text-fg"
                        style={{ fontSize: 18, letterSpacing: "-0.02em" }}
                    >
                        Nebula
                    </span>
                )}
                <button
                    type="button"
                    onClick={toggle}
                    className="flex size-[30px] items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-fg/5 hover:text-fg"
                    aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
                >
                    {expanded ? (
                        <PanelLeft className="size-[15px]" strokeWidth={1.75} />
                    ) : (
                        <PanelRight className="size-[15px]" strokeWidth={1.75} />
                    )}
                </button>
            </div>

            {/* "N" letter under collapse button when icon mode */}
            {!expanded && (
                <div
                    className="serif text-fg"
                    style={{ fontSize: 15, marginBottom: 14 }}
                >
                    N
                </div>
            )}

            {/* nav */}
            <nav
                className={cn(
                    "flex flex-col",
                    expanded ? "gap-0.5 w-full" : "gap-1",
                )}
            >
                <NavItem
                    to="/library"
                    label="Library"
                    icon={
                        <Library
                            className={expanded ? "size-[15px]" : "size-[17px]"}
                            strokeWidth={1.75}
                        />
                    }
                    active={active === "library"}
                    expanded={expanded}
                    onClick={onLibraryClick}
                />
                <NavItem
                    to="/settings"
                    label="Settings"
                    icon={
                        <Settings
                            className={expanded ? "size-[15px]" : "size-[17px]"}
                            strokeWidth={1.75}
                        />
                    }
                    active={active === "settings"}
                    expanded={expanded}
                />
            </nav>

            {/* account, pinned bottom */}
            <div
                className={cn(
                    "mt-auto",
                    expanded ? "w-full" : "",
                )}
            >
                {expanded && <LumDivider strength="faint" className="mb-3.5" />}
                <div
                    className={cn(
                        "flex items-center",
                        expanded ? "gap-2.5" : "justify-center",
                    )}
                >
                    <span
                        className="flex size-[26px] shrink-0 items-center justify-center rounded-full text-fg-secondary"
                        style={{
                            background: "rgba(255, 255, 255, 0.08)",
                            fontSize: 11,
                        }}
                        title={userName}
                    >
                        {initial}
                    </span>
                    {expanded && (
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
                    )}
                </div>
            </div>
        </aside>
    )
}
