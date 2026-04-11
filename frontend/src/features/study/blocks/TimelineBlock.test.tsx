import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { TimelineBlock } from "./TimelineBlock"

describe("TimelineBlock", () => {
  it("renders horizontal timeline", () => {
    render(
      <TimelineBlock
        block={{
          type: "timeline",
          title: "Steps",
          orientation: "horizontal",
          steps: [
            { label: "Step 1", description: "First step", icon: null },
            { label: "Step 2", description: "Second step", icon: null },
          ],
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Steps")).toBeInTheDocument()
    expect(screen.getByText("1")).toBeInTheDocument()
    expect(screen.getByText("2")).toBeInTheDocument()
  })

  it("renders vertical timeline", () => {
    render(
      <TimelineBlock
        block={{
          type: "timeline",
          title: null,
          orientation: "vertical",
          steps: [
            { label: "Start", description: "Beginning", icon: "▶" },
            { label: "End", description: "Finish", icon: "🏁" },
          ],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("1")).toBeInTheDocument()
    expect(screen.getByText("2")).toBeInTheDocument()
  })

  it("shows step description on click", async () => {
    const user = userEvent.setup()

    render(
      <TimelineBlock
        block={{
          type: "timeline",
          title: null,
          orientation: "horizontal",
          steps: [
            { label: "First", description: "Description here", icon: null },
          ],
          source_slides: [],
        }}
      />
    )

    expect(screen.queryByText("Description here")).not.toBeInTheDocument()

    await user.click(screen.getByText("1"))

    expect(screen.getByText("Description here")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <TimelineBlock
        block={{
          type: "timeline",
          title: null,
          orientation: "horizontal",
          steps: [{ label: "Step", description: "Desc", icon: null }],
          source_slides: [2],
        }}
      />
    )

    expect(screen.getByText("s.2")).toBeInTheDocument()
  })
})