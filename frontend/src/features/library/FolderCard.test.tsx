import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { FolderCard } from "./FolderCard"

describe("FolderCard", () => {
  it("renders folder name and item count", () => {
    render(<FolderCard name="2026" itemCount={8} onClick={() => {}} />)

    expect(screen.getByText("2026")).toBeInTheDocument()
    expect(screen.getByText("8 items")).toBeInTheDocument()
  })

  it("uses singular 'item' for count of 1", () => {
    render(<FolderCard name="Solo" itemCount={1} onClick={() => {}} />)

    expect(screen.getByText("1 item")).toBeInTheDocument()
  })

  it("calls onClick when clicked", async () => {
    const onClick = vi.fn()
    render(<FolderCard name="2026" itemCount={8} onClick={onClick} />)

    await userEvent.click(screen.getByText("2026"))
    expect(onClick).toHaveBeenCalledOnce()
  })
})
