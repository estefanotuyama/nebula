import { useState } from "react"
import { NavLink, Outlet, useLocation } from "react-router"
import { ChevronLeft, ChevronRight, LayoutGrid, Settings, Sun, Moon } from "lucide-react"
import { cn } from "@/lib/utils"
import { useTheme } from "@/hooks/useTheme"

const navItems = [
  { to: "/library", label: "Library", icon: LayoutGrid },
  { to: "/settings", label: "Settings", icon: Settings },
]

export default function AppLayout() {
  const { theme, toggleTheme } = useTheme()
  const location = useLocation()
  const isStudyRoute = location.pathname.startsWith("/study/")
  const [isStudySidebarCollapsed, setIsStudySidebarCollapsed] = useState(true)
  const isCollapsed = isStudyRoute && isStudySidebarCollapsed

  return (
    <div className="flex h-dvh bg-background font-sans text-text-secondary">
      {/* Sidebar */}
      <aside
        className={cn(
          "flex shrink-0 flex-col justify-between border-r border-border px-3 py-5 transition-[width] duration-200",
          isCollapsed ? "w-16" : "w-[12.5rem]",
        )}
      >
        <div>
          {/* Logo */}
          <div className="mb-7 flex items-center justify-between gap-2 px-2.5">
            <p className="text-[15px] font-bold tracking-tight text-foreground">
              {isCollapsed ? "N" : "Nebula"}
            </p>
            {isStudyRoute && (
              <button
                type="button"
                onClick={() => setIsStudySidebarCollapsed((prev) => !prev)}
                className="flex size-6 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-subtle hover:text-foreground"
                aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {isCollapsed ? (
                  <ChevronRight className="size-3.5" />
                ) : (
                  <ChevronLeft className="size-3.5" />
                )}
              </button>
            )}
          </div>

          {/* Navigation */}
          <nav className="flex flex-col gap-0.5">
            {navItems.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                aria-label={label}
                title={isCollapsed ? label : undefined}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                    isCollapsed && "justify-center px-0",
                    isActive
                      ? "bg-surface-subtle text-foreground"
                      : "text-text-secondary hover:bg-surface-subtle"
                  )
                }
              >
                <Icon className="size-[18px] text-text-muted" />
                {!isCollapsed && label}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="flex flex-col gap-3">
          {/* Theme Toggle */}
          {isCollapsed ? (
            <button
              onClick={toggleTheme}
              className="flex size-8 items-center justify-center rounded-md bg-surface-subtle text-text-muted transition-colors hover:bg-surface hover:text-foreground"
              aria-label="Toggle theme"
            >
              {theme === "dark" ? (
                <Moon className="size-3.5" />
              ) : (
                <Sun className="size-3.5" />
              )}
            </button>
          ) : (
            <div className="flex rounded-[6px] bg-surface-subtle p-0.5">
              <button
                onClick={toggleTheme}
                className={cn(
                  "flex flex-1 items-center justify-center gap-1 rounded-[4px] py-1 text-[11px] font-medium transition-all duration-150",
                  "hover:scale-[0.98] active:scale-[0.96]",
                  theme === "dark"
                    ? "bg-surface ring-1 ring-ring/60 text-foreground"
                    : "text-text-muted"
                )}
              >
                <Moon className="size-3" />
                Dark
              </button>
              <button
                onClick={toggleTheme}
                className={cn(
                  "flex flex-1 items-center justify-center gap-1 rounded-[4px] py-1 text-[11px] font-medium transition-all duration-150",
                  "hover:scale-[0.98] active:scale-[0.96]",
                  theme === "light"
                    ? "bg-surface ring-1 ring-ring/60 text-foreground"
                    : "text-text-muted"
                )}
              >
                <Sun className="size-3" />
                Light
              </button>
            </div>
          )}

          {/* User */}
          <div className={cn("flex items-center gap-2 px-2.5", isCollapsed && "justify-center px-0")}>
            <div className="flex size-7 items-center justify-center rounded-full bg-surface-avatar text-xs font-semibold text-text-secondary">
              E
            </div>
            <span className={cn("text-xs text-text-secondary", isCollapsed && "hidden")}>
              Estéfano
            </span>
          </div>
        </div>
      </aside>

      {/* Content
          v2: pages own their inner max-width so Library can run wider than
          Study. The shell just gives them a scrollable canvas. */}
      <main className="flex flex-1 justify-center overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
