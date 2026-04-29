import { useState } from "react"
import { NavLink } from "react-router"
import { LayoutGrid, PanelLeft, Settings } from "lucide-react"
import { LumDivider } from "@/components/atmosphere"
import { cn } from "@/lib/utils"

interface IconItemProps {
  to: string
  label: string
  Icon: typeof LayoutGrid
  expanded: boolean
}

function IconItem({ to, label, Icon, expanded }: IconItemProps) {
  return (
    <NavLink
      to={to}
      title={expanded ? undefined : label}
      aria-label={label}
      className={({ isActive }) =>
        cn(
          "flex h-9 items-center gap-2.5 rounded-md px-2.5 transition-colors",
          !expanded && "justify-center",
          isActive ? "text-fg" : "text-fg-muted hover:text-fg",
        )
      }
      style={({ isActive }) =>
        isActive
          ? {
              background: "rgba(244, 245, 251, 0.06)",
              boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.10)",
            }
          : undefined
      }
    >
      <Icon className="size-4 shrink-0" />
      {expanded && (
        <span className="truncate whitespace-nowrap text-[13px]">{label}</span>
      )}
    </NavLink>
  )
}

export function StudySideRail({ userName = "Estéfano" }: { userName?: string }) {
  const [isExpanded, setIsExpanded] = useState(false)
  const initial = userName.charAt(0).toUpperCase()

  return (
    <aside
      className={cn(
        "relative hidden h-full shrink-0 flex-col overflow-hidden pt-8 pb-9 lg:flex",
        isExpanded ? "w-[12.5rem] px-3" : "w-14 px-2",
      )}
      style={{
        transition:
          "width 320ms cubic-bezier(0.32, 0.72, 0, 1), padding 320ms cubic-bezier(0.32, 0.72, 0, 1)",
      }}
    >
      <div className="absolute right-0 top-[10%] bottom-[10%]">
        <LumDivider direction="v" strength="faint" />
      </div>

      <div
        className={cn(
          "flex",
          isExpanded ? "justify-end" : "justify-center",
        )}
      >
        <button
          type="button"
          onClick={() => setIsExpanded((prev) => !prev)}
          className="flex size-9 shrink-0 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-fg/5 hover:text-fg"
          aria-label={isExpanded ? "Collapse sidebar" : "Expand sidebar"}
        >
          <PanelLeft className="size-4" />
        </button>
      </div>

      <div
        className={cn(
          "mt-6 mb-6 flex items-center",
          isExpanded ? "px-2.5" : "justify-center",
        )}
      >
        <span
          className="serif whitespace-nowrap text-fg"
          style={{ fontSize: 18, letterSpacing: "-0.02em" }}
        >
          {isExpanded ? "Nebula" : "N"}
        </span>
      </div>

      <nav className="flex flex-col gap-1">
        <IconItem to="/library" label="Library" Icon={LayoutGrid} expanded={isExpanded} />
        <IconItem to="/settings" label="Settings" Icon={Settings} expanded={isExpanded} />
      </nav>

      <div
        className={cn(
          "mt-auto flex items-center",
          isExpanded ? "gap-2 px-2.5" : "justify-center",
        )}
      >
        <span
          className="flex size-7 shrink-0 items-center justify-center rounded-full text-fg-secondary"
          style={{
            background: "rgba(255, 255, 255, 0.08)",
            fontSize: 11,
          }}
          title={userName}
          aria-label={userName}
        >
          {initial}
        </span>
        {isExpanded && (
          <span
            className="truncate whitespace-nowrap text-fg-secondary"
            style={{ fontSize: 12 }}
          >
            {userName}
          </span>
        )}
      </div>
    </aside>
  )
}
