import { memo, useMemo } from "react";
import dagre from "dagre";
import "@xyflow/react/dist/style.css";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
} from "@xyflow/react";

import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";

type FlowBlockProps = {
  block: CanvasBlock;
};

type FlowNodeData = {
  label: string;
  style: "default" | "highlight" | "muted";
};

const NODE_HEIGHT = 52;
const NODE_WIDTH = 176;

export function FlowBlock({ block }: FlowBlockProps) {
  const title = optionalString(block.payload, "title");
  const nodes = records(block.payload.nodes);
  const edges = records(block.payload.edges);
  const layout = useMemo(
    () =>
      createLayout(
        nodes,
        edges,
        block.payload.flow_type === "hierarchy" ? "TB" : "LR",
      ),
    [edges, nodes, block.payload.flow_type],
  );

  return (
    <section>
      {title === undefined ? null : (
        <h3 className="mb-3 font-heading text-2xl text-fg">{title}</h3>
      )}
      {typeof ResizeObserver === "undefined" ? (
        <FlowSummary nodes={nodes} />
      ) : (
        <div className="h-[24rem] w-full overflow-hidden rounded-lg border border-edge bg-bg-elev">
          <ReactFlowProvider>
            <ReactFlow
              edges={layout.edges}
              // xyflow puts every node and edge in the tab order by default, so a six-node diagram
              // adds eleven focus stops reading "Edge from request to tutor". Nothing here is
              // actionable -- not draggable, not connectable -- so the stops are pure noise. The
              // nodes stay in the DOM and readable; they just stop being keyboard destinations.
              edgesFocusable={false}
              fitView
              nodes={layout.nodes}
              nodeTypes={nodeTypes}
              nodesConnectable={false}
              nodesDraggable={false}
              nodesFocusable={false}
              panOnDrag
              proOptions={{ hideAttribution: true }}
            >
              <Background color="var(--edge-faint)" />
              <Controls showInteractive={false} />
            </ReactFlow>
          </ReactFlowProvider>
        </div>
      )}
    </section>
  );
}

function FlowSummary({ nodes }: { nodes: Record<string, unknown>[] }) {
  return (
    <ol className="grid gap-2 rounded-lg bg-surface p-4">
      {nodes.map((node, index) => (
        <li
          className="rounded-md bg-surface-2 px-3 py-2 text-sm text-fg-secondary"
          key={index}
        >
          {optionalString(node, "label")}
        </li>
      ))}
    </ol>
  );
}

function createLayout(
  blockNodes: Record<string, unknown>[],
  blockEdges: Record<string, unknown>[],
  direction: "LR" | "TB",
): { edges: Edge[]; nodes: Node<FlowNodeData>[] } {
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ nodesep: 48, rankdir: direction, ranksep: 64 });
  for (const node of blockNodes) {
    const id = optionalString(node, "id");
    if (id !== undefined)
      graph.setNode(id, { height: NODE_HEIGHT, width: NODE_WIDTH });
  }
  for (const edge of blockEdges) {
    const source = optionalString(edge, "source");
    const target = optionalString(edge, "target");
    if (source !== undefined && target !== undefined)
      graph.setEdge(source, target);
  }
  dagre.layout(graph);

  return {
    nodes: blockNodes.flatMap((node) => {
      const id = optionalString(node, "id");
      if (id === undefined) return [];
      const position = graph.node(id);
      const style = optionalString(node, "style");
      return [
        {
          data: {
            label: optionalString(node, "label") ?? id,
            style:
              style === "highlight" || style === "muted" ? style : "default",
          },
          id,
          position: {
            x: position.x - NODE_WIDTH / 2,
            y: position.y - NODE_HEIGHT / 2,
          },
          type: "nebula",
        },
      ];
    }),
    edges: blockEdges.flatMap((edge, index) => {
      const source = optionalString(edge, "source");
      const target = optionalString(edge, "target");
      if (source === undefined || target === undefined) return [];
      const style = optionalString(edge, "style");
      return [
        {
          animated: style === "animated",
          id: `edge-${index}`,
          label: optionalString(edge, "label"),
          source,
          style:
            style === "dashed"
              ? { stroke: "var(--fg-muted)", strokeDasharray: "5 4" }
              : { stroke: "var(--fg-muted)" },
          target,
        },
      ];
    }),
  };
}

const FlowNode = memo(function FlowNode({ data }: { data: FlowNodeData }) {
  const tone =
    data.style === "highlight"
      ? "bg-brand-soft text-fg"
      : data.style === "muted"
        ? "bg-surface text-fg-muted"
        : "bg-surface-2 text-fg-secondary";
  return (
    <>
      <Handle className="!opacity-0" position={Position.Left} type="target" />
      <div
        className={`rounded-md border border-edge px-3 py-2 text-center text-sm ${tone}`}
      >
        {data.label}
      </div>
      <Handle className="!opacity-0" position={Position.Right} type="source" />
    </>
  );
});

const nodeTypes = { nebula: FlowNode };
