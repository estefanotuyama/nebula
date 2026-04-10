import { NavLink, Outlet } from "react-router"
import { LayoutGrid, Settings } from "lucide-react"
import { cn } from "@/lib/utils"

const navItems = [
  { to: "/library", label: "Library", icon: LayoutGrid },
  { to: "/settings", label: "Settings", icon: Settings },
]

export default function AppLayout() {
  return (
    <div className="flex h-dvh bg-background font-sans text-[var(--text-secondary)]">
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
                      ? "bg-[rgba(255,255,255,0.03)] text-foreground"
                      : "text-[var(--text-secondary)] hover:bg-[rgba(255,255,255,0.03)]"
                  )
                }
              >
                <Icon className="size-[18px] text-[var(--text-muted)]" />
                {label}
              </NavLink>
            ))}
          </nav>
        </div>

        {/* User */}
        <div className="flex items-center gap-2 px-2.5">
          <div className="flex size-7 items-center justify-center rounded-full bg-[rgba(255,255,255,0.06)] text-xs font-semibold text-[var(--text-secondary)]">
            E
          </div>
          <span className="text-xs text-[var(--text-secondary)]">
            Estéfano
          </span>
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
