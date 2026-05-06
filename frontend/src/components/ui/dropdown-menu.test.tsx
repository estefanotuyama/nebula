import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuPopup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

describe("DropdownMenu", () => {
  it("runs item actions without bubbling to parent click handlers", async () => {
    const onAction = vi.fn()
    const onParentClick = vi.fn()

    render(
      <div onClick={onParentClick}>
        <DropdownMenu>
          <DropdownMenuTrigger aria-label="Actions">Open</DropdownMenuTrigger>
          <DropdownMenuPopup>
            <DropdownMenuItem onClick={onAction}>Rename</DropdownMenuItem>
          </DropdownMenuPopup>
        </DropdownMenu>
      </div>,
    )

    await userEvent.click(screen.getByRole("button", { name: "Actions" }))
    onParentClick.mockClear()
    await userEvent.click(await screen.findByText("Rename"))

    await waitFor(() => expect(onAction).toHaveBeenCalledTimes(1))
    expect(onParentClick).not.toHaveBeenCalled()
  })
})
