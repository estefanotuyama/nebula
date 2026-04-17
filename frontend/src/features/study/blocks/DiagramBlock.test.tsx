import { render, screen, fireEvent, act } from "@testing-library/react"
import { describe, expect, it, vi, afterEach } from "vitest"

import { DiagramBlock } from "./DiagramBlock"

function advanceNodeReveals(nodeCount: number) {
  for (let i = 0; i < nodeCount; i++) {
    act(() => { vi.advanceTimersByTime(80) })
  }
}

describe("DiagramBlock", () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it("renders flowchart type", () => {
    vi.useFakeTimers()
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

    advanceNodeReveals(2)

    expect(screen.getByText("Flow")).toBeInTheDocument()
    expect(screen.getByText("Node 1")).toBeInTheDocument()
    expect(screen.getByText("Node 2")).toBeInTheDocument()
  })

  it("renders tree type", () => {
    vi.useFakeTimers()
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: null,
          diagram_type: "tree",
          nodes: [
            { id: "a", label: "Root", description: null, style: "highlight" },
            { id: "b", label: "Child", description: null, style: "default" },
          ],
          edges: [{ from: "a", to: "b", label: null, style: "dashed" }],
          source_slides: [],
        }}
      />
    )

    advanceNodeReveals(2)

    expect(screen.getByText("Root")).toBeInTheDocument()
    expect(screen.getByText("Child")).toBeInTheDocument()
  })

  it("renders graph type", () => {
    vi.useFakeTimers()
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: "Graph",
          diagram_type: "graph",
          nodes: [
            { id: "g1", label: "Node A", description: null, style: "default" },
            { id: "g2", label: "Node B", description: null, style: "default" },
          ],
          edges: [{ from: "g1", to: "g2", label: "connects", style: "solid" }],
          source_slides: [2],
        }}
      />
    )

    advanceNodeReveals(2)

    expect(screen.getByText("Graph")).toBeInTheDocument()
    expect(screen.getByText("Node A")).toBeInTheDocument()
    expect(screen.getByText("Node B")).toBeInTheDocument()
  })

  it("renders er type", () => {
    vi.useFakeTimers()
    render(
      <DiagramBlock
        block={{
          type: "diagram",
          title: "ER Diagram",
          diagram_type: "er",
          nodes: [
            { id: "e1", label: "User", description: null, style: "highlight" },
            { id: "e2", label: "Order", description: null, style: "default" },
          ],
          edges: [{ from: "e1", to: "e2", label: "has", style: "solid" }],
          source_slides: [3],
        }}
      />
    )

    advanceNodeReveals(2)

    expect(screen.getByText("ER Diagram")).toBeInTheDocument()
    expect(screen.getByText("User")).toBeInTheDocument()
    expect(screen.getByText("Order")).toBeInTheDocument()
  })

  it("renders cycle type", () => {
    vi.useFakeTimers()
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

    advanceNodeReveals(2)

    expect(screen.getByText("Circle 1")).toBeInTheDocument()
    expect(screen.getByText("Circle 2")).toBeInTheDocument()
  })

  it("shows description on node click", () => {
    vi.useFakeTimers()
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

    advanceNodeReveals(1)

    expect(screen.queryByText("This is the description")).not.toBeInTheDocument()

    const nodeEl = screen.getByText("Click Me")
    fireEvent.click(nodeEl)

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
