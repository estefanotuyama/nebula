import { useState } from "react"
import { SourceBadge } from "./SourceBadge"

interface DiagramBlockProps {
  block: {
    type: "diagram"
    title: string | null
    diagram_type: "flowchart" | "tree" | "graph" | "er" | "cycle"
    nodes: {
      id: string
      label: string
      description: string | null
      style: "default" | "highlight" | "muted"
    }[]
    edges: {
      from: string
      to: string
      label: string | null
      style: "solid" | "dashed"
    }[]
    source_slides: number[]
  }
}

interface NodePosition {
  id: string
  x: number
  y: number
  label: string
  description: string | null
  style: "default" | "highlight" | "muted"
}

function calculateLayout(
  nodes: DiagramBlockProps["block"]["nodes"],
  diagramType: DiagramBlockProps["block"]["diagram_type"]
): NodePosition[] {
  const nodeWidth = 120
  const nodeHeight = 40
  const padding = 40

  if (diagramType === "cycle") {
    const radius = Math.max(150, nodes.length * 40)
    const centerX = 200
    const centerY = radius + padding

    return nodes.map((node, idx) => {
      const angle = (2 * Math.PI * idx) / nodes.length - Math.PI / 2
      return {
        ...node,
        x: centerX + radius * Math.cos(angle) - nodeWidth / 2,
        y: centerY + radius * Math.sin(angle) - nodeHeight / 2,
      }
    })
  }

  if (diagramType === "tree" || diagramType === "graph") {
    const cols = Math.ceil(Math.sqrt(nodes.length))
    return nodes.map((node, idx) => ({
      ...node,
      x: padding + (idx % cols) * (nodeWidth + 40),
      y: padding + Math.floor(idx / cols) * (nodeHeight + 40),
    }))
  }

  if (diagramType === "er") {
    const cols = Math.ceil(Math.sqrt(nodes.length))
    return nodes.map((node, idx) => ({
      ...node,
      x: padding + (idx % cols) * (nodeWidth + 60),
      y: padding + Math.floor(idx / cols) * (nodeHeight + 60),
    }))
  }

  return nodes.map((node, idx) => ({
    ...node,
    x: padding + idx * (nodeWidth + 60),
    y: padding,
  }))
}

function getNodeStyle(style: "default" | "highlight" | "muted") {
  switch (style) {
    case "highlight":
      return "fill-surface border-2 border-nebula-cyan stroke-nebula-cyan"
    case "muted":
      return "fill-surface-subtle border border-nebula-red/50 stroke-nebula-red/30"
    default:
      return "fill-surface border border-border stroke-border"
  }
}

export function DiagramBlock({ block }: DiagramBlockProps) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null)

  const positions = calculateLayout(block.nodes, block.diagram_type)

  const nodeWidth = 120
  const nodeHeight = 40

  const maxX = Math.max(...positions.map((p) => p.x + nodeWidth), 400)
  const maxY = Math.max(...positions.map((p) => p.y + nodeHeight), 200)
  const width = maxX + 40
  const height = maxY + 120

  const nodeMap = new Map(positions.map((p) => [p.id, p]))

  return (
    <div className="group my-[18px]">
      {block.title && (
        <h3 className="mb-3 text-lg font-semibold text-foreground">{block.title}</h3>
      )}

      <div className="overflow-x-auto rounded-lg border border-border bg-surface-subtle p-4">
        <svg width={width} height={height} className="mx-auto">
          {block.edges.map((edge, idx) => {
            const fromNode = nodeMap.get(edge.from)
            const toNode = nodeMap.get(edge.to)
            if (!fromNode || !toNode) return null

            const x1 = fromNode.x + nodeWidth / 2
            const y1 = fromNode.y + nodeHeight / 2
            const x2 = toNode.x + nodeWidth / 2
            const y2 = toNode.y + nodeHeight / 2

            const midX = (x1 + x2) / 2
            const midY = (y1 + y2) / 2

            return (
              <g key={idx}>
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  className={`stroke-2 ${
                    edge.style === "dashed" ? "stroke-dashed" : "stroke-solid"
                  } stroke-text-muted`}
                  strokeDasharray={edge.style === "dashed" ? "8,4" : undefined}
                />
                {edge.label && (
                  <rect
                    x={midX - 20}
                    y={midY - 10}
                    width={40}
                    height={20}
                    rx={4}
                    className="fill-background stroke-border"
                  />
                )}
                {edge.label && (
                  <text
                    x={midX}
                    y={midY + 4}
                    textAnchor="middle"
                    className="fill-text-muted text-[10px]"
                  >
                    {edge.label}
                  </text>
                )}
              </g>
            )
          })}

          {positions.map((node) => {
            const isSelected = selectedNode === node.id
            const isHoverable = node.description !== null

            return (
              <g
                key={node.id}
                onClick={() => setSelectedNode(isSelected ? null : node.id)}
                className={isHoverable ? "cursor-pointer" : ""}
              >
                <rect
                  x={node.x}
                  y={node.y}
                  width={nodeWidth}
                  height={nodeHeight}
                  rx={6}
                  className={`transition-all ${getNodeStyle(node.style)} ${
                    isSelected ? "stroke-nebula-cyan stroke-2" : ""
                  }`}
                />
                <text
                  x={node.x + nodeWidth / 2}
                  y={node.y + nodeHeight / 2 + 4}
                  textAnchor="middle"
                  className="fill-foreground text-sm font-medium"
                >
                  {node.label}
                </text>
              </g>
            )
          })}
        </svg>
      </div>

      {selectedNode && (
        <div className="mt-3 rounded-lg border border-nebula-cyan/30 bg-nebula-cyan-bg p-3">
          <p className="text-sm text-text-secondary">
            {nodeMap.get(selectedNode)?.description}
          </p>
        </div>
      )}

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}