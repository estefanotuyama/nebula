import { memo, useEffect, useMemo, useState } from "react"
import {
  ReactFlow,
  ReactFlowProvider,
  Controls,
  Handle,
  Position,
  type Node,
  type Edge,
} from "@xyflow/react"
import dagre from "@dagrejs/dagre"
import { Eyebrow, NebCard } from "@/components/atmosphere"
import { useBlockInView } from "@/features/study/useBlockInView"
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

interface NebulaNodeData {
  label: string
  description: string | null
  nodeStyle: "default" | "highlight" | "muted"
  direction: "TB" | "LR"
  [key: string]: unknown
}

const nodeStyleMap: Record<
  NebulaNodeData["nodeStyle"],
  { background: string; boxShadow: string; color: string }
> = {
  highlight: {
    background: "rgba(244, 245, 251, 0.06)",
    boxShadow:
      "inset 0 0 0 1px rgba(244, 245, 251, 0.18), 0 0 24px -8px rgba(244, 245, 251, 0.18)",
    color: "var(--fg)",
  },
  muted: {
    background: "rgba(244, 245, 251, 0.02)",
    boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.05)",
    color: "var(--fg-muted)",
  },
  default: {
    background: "rgba(244, 245, 251, 0.03)",
    boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.08)",
    color: "var(--fg-secondary)",
  },
}

const NebulaNode = memo(({ data }: { data: NebulaNodeData }) => {
  const isHorizontal = data.direction === "LR"
  const tone = nodeStyleMap[data.nodeStyle] ?? nodeStyleMap.default
  return (
    <>
      <Handle
        type="target"
        position={isHorizontal ? Position.Left : Position.Top}
        className="!opacity-0"
      />
      <div
        className="serif max-w-[12.5rem] rounded-md px-4 py-2 text-center whitespace-normal break-words"
        style={{
          fontSize: 13.5,
          fontWeight: 500,
          background: tone.background,
          boxShadow: tone.boxShadow,
          color: tone.color,
        }}
      >
        {data.label}
      </div>
      <Handle
        type="source"
        position={isHorizontal ? Position.Right : Position.Bottom}
        className="!opacity-0"
      />
    </>
  )
})

NebulaNode.displayName = "NebulaNode"

const nodeTypes = { nebulaNode: NebulaNode }

const NODE_WIDTH = 200
const NODE_HEIGHT = 60

function getDagreLayout(
  blockNodes: DiagramBlockProps["block"]["nodes"],
  blockEdges: DiagramBlockProps["block"]["edges"],
  direction: "TB" | "LR",
): { nodes: Node[]; edges: Edge[] } {
  const g = new dagre.graphlib.Graph()
  g.setDefaultEdgeLabel(() => ({}))
  g.setGraph({ rankdir: direction, nodesep: 60, ranksep: 80 })

  blockNodes.forEach((node) => {
    g.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT })
  })

  blockEdges.forEach((edge) => {
    g.setEdge(edge.from, edge.to)
  })

  dagre.layout(g)

  const nodes: Node[] = blockNodes.map((node) => {
    const pos = g.node(node.id)
    return {
      id: node.id,
      position: { x: pos.x - NODE_WIDTH / 2, y: pos.y - NODE_HEIGHT / 2 },
      data: { label: node.label, description: node.description, nodeStyle: node.style, direction },
      type: "nebulaNode",
    }
  })

  const edges: Edge[] = blockEdges.map((edge, i) => ({
    id: `e-${i}`,
    source: edge.from,
    target: edge.to,
    label: edge.label ?? undefined,
    style: edge.style === "dashed" ? { strokeDasharray: "8,4" } : undefined,
    animated: edge.style === "dashed",
  }))

  return { nodes, edges }
}

function getCycleLayout(
  blockNodes: DiagramBlockProps["block"]["nodes"],
  blockEdges: DiagramBlockProps["block"]["edges"],
): { nodes: Node[]; edges: Edge[] } {
  const radius = Math.max(150, blockNodes.length * 40)
  const centerX = radius + 40
  const centerY = radius + 40

  const nodes: Node[] = blockNodes.map((node, idx) => {
    const angle = (2 * Math.PI * idx) / blockNodes.length - Math.PI / 2
    return {
      id: node.id,
      position: {
        x: centerX + radius * Math.cos(angle) - NODE_WIDTH / 2,
        y: centerY + radius * Math.sin(angle) - NODE_HEIGHT / 2,
      },
      data: { label: node.label, description: node.description, nodeStyle: node.style, direction: "TB" as const },
      type: "nebulaNode",
    }
  })

  const edges: Edge[] = blockEdges.map((edge, i) => ({
    id: `e-${i}`,
    source: edge.from,
    target: edge.to,
    label: edge.label ?? undefined,
    style: edge.style === "dashed" ? { strokeDasharray: "8,4" } : undefined,
    animated: edge.style === "dashed",
  }))

  return { nodes, edges }
}

function getContainerHeight(nodeCount: number): number {
  if (nodeCount <= 3) return 280
  if (nodeCount <= 6) return 380
  return 500
}

export function DiagramBlock({ block }: DiagramBlockProps) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null)
  const { ref, isInView } = useBlockInView()
  const [revealedCount, setRevealedCount] = useState(0)

  const direction = block.diagram_type === "er" ? "LR" as const : "TB" as const
  const containerHeight = getContainerHeight(block.nodes.length)

  const { nodes: allNodes, edges: allEdges } = useMemo(() => {
    if (block.diagram_type === "cycle") {
      return getCycleLayout(block.nodes, block.edges)
    }
    return getDagreLayout(block.nodes, block.edges, direction)
  }, [block.nodes, block.edges, block.diagram_type, direction])

  useEffect(() => {
    if (!isInView || revealedCount >= allNodes.length) return

    const timer = setTimeout(() => {
      setRevealedCount((c) => c + 1)
    }, 80)

    return () => clearTimeout(timer)
  }, [isInView, revealedCount, allNodes.length])

  const visibleNodes = allNodes.slice(0, revealedCount)
  const visibleNodeIds = new Set(visibleNodes.map((n) => n.id))
  const visibleEdges = revealedCount >= allNodes.length
    ? allEdges
    : allEdges.filter((e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target))

  const selectedData = selectedNode
    ? block.nodes.find((n) => n.id === selectedNode)
    : null

  return (
    <div ref={ref} className="group my-5">
      {block.title && (
        <h3
          className="serif mb-3 text-fg"
          style={{
            fontSize: 22,
            fontWeight: 500,
            lineHeight: 1.25,
            letterSpacing: "-0.015em",
          }}
        >
          {block.title}
        </h3>
      )}

      <NebCard padding={0}>
        <div style={{ height: containerHeight }}>
          <ReactFlowProvider>
            <ReactFlow
              nodes={visibleNodes}
              edges={visibleEdges}
              nodeTypes={nodeTypes}
              onNodeClick={(_, node) =>
                setSelectedNode(selectedNode === node.id ? null : node.id)
              }
              fitView
              fitViewOptions={{ padding: 0.2 }}
              nodesDraggable={false}
              nodesConnectable={false}
              elementsSelectable={false}
              panOnDrag
              zoomOnScroll
              preventScrolling
              proOptions={{ hideAttribution: true }}
            >
              <Controls showInteractive={false} />
            </ReactFlow>
          </ReactFlowProvider>
        </div>
      </NebCard>

      {selectedData?.description && (
        <div
          className="mt-3 rounded-md px-4 py-3"
          style={{
            background: "rgba(244, 245, 251, 0.03)",
            boxShadow:
              "inset 0 0 0 1px rgba(244, 245, 251, 0.06), 0 0 30px -10px var(--info-soft)",
          }}
        >
          <Eyebrow as="span">{selectedData.label}</Eyebrow>
          <p
            className="mt-1.5 text-fg-secondary"
            style={{ fontSize: 14, lineHeight: 1.6 }}
          >
            {selectedData.description}
          </p>
        </div>
      )}

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
