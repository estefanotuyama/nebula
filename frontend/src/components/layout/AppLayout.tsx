import { NavLink, Outlet } from "react-router"
import { LayoutGrid, Settings, Sun, Moon } from "lucide-react"
import { cn } from "@/lib/utils"
import { useTheme } from "@/hooks/useTheme"

const navItems = [
  { to: "/library", label: "Library", icon: LayoutGrid },
  { to: "/settings", label: "Settings", icon: Settings },
]

export default function AppLayout() {
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="flex h-dvh bg-background font-sans text-text-secondary">
      {/* Sidebar */}
      <aside className="flex w-[200px] shrink-0 flex-col justify-between border-r border-border px-3 py-5">
        <div>
          {/* Logo */}
          <p className="mb-7 px-2.5 text-[15px] font-bold tracking-tight text-foreground">
            Nebula
          </p>

          {/* Navigation */}
          <nav className="flex flex-col gap-0.5">
            {navItems.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                    isActive
                      ? "bg-surface-subtle text-foreground"
                      : "text-text-secondary hover:bg-surface-subtle"
                  )
                }
              >
                <Icon className="size-[18px] text-text-muted" />
                {label}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="flex flex-col gap-3">
          {/* Theme Toggle */}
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

          {/* User */}
          <div className="flex items-center gap-2 px-2.5">
            <div className="flex size-7 items-center justify-center rounded-full bg-surface-avatar text-xs font-semibold text-text-secondary">
              E
            </div>
            <span className="text-xs text-text-secondary">
              Estéfano
            </span>
          </div>
        </div>
      </aside>

      {/* Content */}
      <main className="flex flex-1 justify-center overflow-y-auto px-8 py-10">
        <div className="w-full max-w-[720px]">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
