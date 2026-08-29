import dagre from "dagre";
import type { Edge, Node } from "@xyflow/react";

import { optionalString } from "./payload";

export type FlowNodeData = {
  // The node carries the direction because its handles have to face the way the graph flows: a
  // top-down graph whose handles sit left and right draws every edge as an S-curve.
  direction: "LR" | "TB";
  label: string;
  style: "default" | "highlight" | "muted";
};

export type FlowGraphPlan = {
  direction: "LR" | "TB";
  edges: Edge[];
  frameHeight: number;
  frameWidth: number;
  kind: "graph";
  nodes: Node<FlowNodeData>[];
  scale: number;
};

export type FlowPlan = { kind: "summary" } | FlowGraphPlan;

const NODE_HEIGHT = 52;
const NODE_WIDTH = 176;

// Half of this pads each side of the drawing, so FRAME_PADDING and the renderer's fitView padding
// ("17px") describe the same gap and the measured frame matches the height planned here.
export const FRAME_PADDING = 34;
export const FRAME_PADDING_EACH_SIDE = FRAME_PADDING / 2;

// Node labels are text-sm. Below this the drawing is present but unreadable, which is the whole
// defect: a 6-node chain used to render at scale(0.5) as 19px of graph in a 382px frame.
export const LEGIBLE_SCALE = 0.8;

// Nodes render at exactly the width dagre reserved for them. Anything narrower leaves each node
// left-aligned inside its own slot, which reads as a ragged column rather than a flow.
export const NODE_RENDER_WIDTH = NODE_WIDTH;

const MAX_FRAME_HEIGHT = 640;
const TALL_FRAME_THRESHOLD = MAX_FRAME_HEIGHT * 0.75;
const MIN_TALL_ASPECT_RATIO = 0.5;
const MIN_TALL_OCCUPIED_AREA = 0.3;

/**
 * Decide how a flow renders, or that it cannot: direction, frame size, and fitted scale.
 *
 * Appendix A2 says a diagram must earn its render. This enforces that in the renderer rather than
 * hoping the Composer judges well -- a graph that cannot reach LEGIBLE_SCALE in the space available
 * degrades to the structured summary instead of shrinking into illegibility.
 *
 * The frame is the drawing plus padding, not the pane. Reporting only a height left the renderer
 * to stretch the box with w-full, which painted the leftover width as an empty dot grid.
 */
export function planFlow(
  blockNodes: Record<string, unknown>[],
  blockEdges: Record<string, unknown>[],
  flowType: string | undefined,
  paneWidth: number,
): FlowPlan {
  // A hierarchy is top-down because that is what a hierarchy means, not because it fits better.
  // Every other flow takes whichever direction the space actually rewards: a 6-node chain is
  // 1376x52 laid out LR and 176x632 laid out TB, and only the second one stays legible in a pane.
  const directions: ("LR" | "TB")[] = flowType === "hierarchy" ? ["TB"] : ["LR", "TB"];

  let best: { direction: "LR" | "TB"; layout: Layout; scale: number } | null = null;
  for (const direction of directions) {
    const layout = createLayout(blockNodes, blockEdges, direction);
    const scale = fitScale(layout, paneWidth);
    if (best === null || scale > best.scale) {
      best = { direction, layout, scale };
    }
  }
  if (best === null || best.scale < LEGIBLE_SCALE) {
    return { kind: "summary" };
  }

  const frameHeight = Math.min(
    Math.round(best.layout.height * best.scale) + FRAME_PADDING,
    MAX_FRAME_HEIGHT,
  );
  const frameWidth = Math.min(
    Math.round(best.layout.width * best.scale) + FRAME_PADDING,
    paneWidth,
  );
  const aspectRatio = frameWidth / frameHeight;
  const occupiedArea = (frameWidth * frameHeight) / (paneWidth * MAX_FRAME_HEIGHT);
  if (
    frameHeight >= TALL_FRAME_THRESHOLD &&
    (aspectRatio < MIN_TALL_ASPECT_RATIO || occupiedArea < MIN_TALL_OCCUPIED_AREA)
  ) {
    return { kind: "summary" };
  }

  return {
    direction: best.direction,
    edges: best.layout.edges,
    frameHeight,
    frameWidth,
    kind: "graph",
    nodes: best.layout.nodes,
    scale: best.scale,
  };
}

function fitScale(layout: Layout, paneWidth: number): number {
  const availableWidth = paneWidth - FRAME_PADDING;
  const availableHeight = MAX_FRAME_HEIGHT - FRAME_PADDING;
  if (availableWidth <= 0 || layout.width === 0 || layout.height === 0) {
    return 0;
  }
  return Math.min(availableWidth / layout.width, availableHeight / layout.height, 1);
}

type Layout = {
  edges: Edge[];
  height: number;
  nodes: Node<FlowNodeData>[];
  width: number;
};

function createLayout(
  blockNodes: Record<string, unknown>[],
  blockEdges: Record<string, unknown>[],
  direction: "LR" | "TB",
): Layout {
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ nodesep: 48, rankdir: direction, ranksep: 64 });
  for (const node of blockNodes) {
    const id = optionalString(node, "id");
    if (id !== undefined) graph.setNode(id, { height: NODE_HEIGHT, width: NODE_WIDTH });
  }
  for (const edge of blockEdges) {
    const source = optionalString(edge, "source");
    const target = optionalString(edge, "target");
    if (source !== undefined && target !== undefined) graph.setEdge(source, target);
  }
  dagre.layout(graph);
  const size = graph.graph();

  return {
    height: size.height ?? 0,
    width: size.width ?? 0,
    nodes: blockNodes.flatMap((node) => {
      const id = optionalString(node, "id");
      if (id === undefined) return [];
      const position = graph.node(id);
      const style = optionalString(node, "style");
      return [
        {
          data: {
            direction,
            label: optionalString(node, "label") ?? id,
            style: style === "highlight" || style === "muted" ? style : "default",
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
