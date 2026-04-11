import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { DiagramBlock } from "./DiagramBlock"

describe("DiagramBlock", () => {
  it("renders flowchart type", () => {
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: "Flow",
          diagram_type: "flowchart",
          nodes: [
            { id: "n1", label: "Node 1", description: null, style: "default" },
            { id: "n2", label: "Node 2", description: "Node 2 desc", style: "default" },
          ],
          edges: [{ from: "n1", to: "n2", label: "next", style: "solid" }],
          source_slides: [1],
        }}
      />
    )

    expect(screen.getByText("Flow")).toBeInTheDocument()
    expect(screen.getByText("Node 1")).toBeInTheDocument()
    expect(screen.getByText("Node 2")).toBeInTheDocument()
  })

  it("renders hierarchy type", () => {
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: null,
          diagram_type: "hierarchy",
          nodes: [
            { id: "a", label: "Root", description: null, style: "highlight" },
            { id: "b", label: "Child", description: null, style: "default" },
          ],
          edges: [{ from: "a", to: "b", label: null, style: "dashed" }],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Root")).toBeInTheDocument()
    expect(screen.getByText("Child")).toBeInTheDocument()
  })

  it("renders cycle type", () => {
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: "Cycle",
          diagram_type: "cycle",
          nodes: [
            { id: "c1", label: "Circle 1", description: null, style: "default" },
            { id: "c2", label: "Circle 2", description: null, style: "default" },
          ],
          edges: [{ from: "c1", to: "c2", label: null, style: "solid" }],
          source_slides: [],
        }}
      />
    )

    expect(screen.getByText("Circle 1")).toBeInTheDocument()
    expect(screen.getByText("Circle 2")).toBeInTheDocument()
  })

  it("shows description on node click", async () => {
    const user = userEvent.setup()

    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: null,
          diagram_type: "flowchart",
          nodes: [
            { id: "n1", label: "Click Me", description: "This is the description", style: "default" },
          ],
          edges: [],
          source_slides: [],
        }}
      />
    )

    expect(screen.queryByText("This is the description")).not.toBeInTheDocument()

    await user.click(screen.getByText("Click Me"))

    expect(screen.getByText("This is the description")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: null,
          diagram_type: "flowchart",
          nodes: [{ id: "n1", label: "Node", description: null, style: "default" }],
          edges: [],
          source_slides: [4],
        }}
      />
    )

    expect(screen.getByText("s.4")).toBeInTheDocument()
  })
})