import { Menu } from "@base-ui/react/menu"

import { cn } from "@/lib/utils"

const DropdownMenu = Menu.Root
const DropdownMenuTrigger = Menu.Trigger

function DropdownMenuPopup({ className, ...props }: Menu.Popup.Props) {
  return (
    <Menu.Portal>
      <Menu.Positioner
        sideOffset={4}
        positionMethod="fixed"
        className="z-[100]"
      >
        <Menu.Popup
          className={cn(
            "min-w-36 rounded-lg border border-border bg-card p-1 shadow-lg transition-all data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0",
            className,
          )}
          {...props}
        />
      </Menu.Positioner>
    </Menu.Portal>
  )
}

function DropdownMenuItem({
  className,
  variant,
  onClick,
  ...props
}: Omit<Menu.Item.Props, "onClick"> & {
  variant?: "destructive"
  onClick?: () => void
}) {
  return (
    <Menu.Item
      className={cn(
        "cursor-pointer rounded-md px-2.5 py-1.5 text-sm outline-none data-[highlighted]:bg-surface-hover",
        variant === "destructive"
          ? "text-nebula-rose"
          : "text-foreground",
        className,
      )}
      onClick={(event) => {
        // Stop React-tree bubbling so parent click handlers (e.g. row/tile
        // navigation) don't fire — the menu popup is portaled, but React's
        // synthetic events still bubble through the component tree.
        event.stopPropagation()
        onClick?.()
      }}
      {...props}
    />
  )
}

export { DropdownMenu, DropdownMenuTrigger, DropdownMenuPopup, DropdownMenuItem }
