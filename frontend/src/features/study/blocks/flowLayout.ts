import dagre from "dagre";
import { MarkerType, type Edge, type Node, type XYPosition } from "@xyflow/react";

import { optionalString } from "./payload";

export type FlowNodeData = {
  direction: "LR" | "TB";
  label: string;
  lines: string[];
  style: "default" | "highlight" | "muted";
};

export type FlowGraphPlan = {
  direction: "LR" | "TB";
  edges: FlowEdge[];
  frameHeight: number;
  frameWidth: number;
  kind: "graph";
  nodes: Node<FlowNodeData>[];
  scale: number;
};

export type FlowPlan = { kind: "summary" } | FlowGraphPlan;

const NODE_HEIGHT = 52;
const NODE_WIDTH = 176;
const NODE_LINE_HEIGHT = 20;
const NODE_VERTICAL_PADDING = 16;
const NODE_CONTENT_WIDTH = NODE_WIDTH - 26;
const EDGE_LABEL_HEIGHT = 20;

export const FRAME_PADDING = 34;
export const FRAME_PADDING_EACH_SIDE = FRAME_PADDING / 2;

// Below this scale node labels are not legible.
const LEGIBLE_SCALE = 0.8;

const MAX_FRAME_HEIGHT = 640;
const TALL_FRAME_THRESHOLD = MAX_FRAME_HEIGHT * 0.75;
const MIN_TALL_ASPECT_RATIO = 0.5;
const MIN_TALL_OCCUPIED_AREA = 0.3;

/** Plan a legible flow frame or fall back to its structured summary. */
export function planFlow(
  blockNodes: Record<string, unknown>[],
  blockEdges: Record<string, unknown>[],
  flowType: string | undefined,
  paneWidth: number,
  textWidth: TextWidth = conservativeTextWidth,
): FlowPlan {
  // Hierarchy direction is semantic; other flows choose the better-fitting direction.
  const directions: ("LR" | "TB")[] = flowType === "hierarchy" ? ["TB"] : ["LR", "TB"];

  let best: { direction: "LR" | "TB"; layout: Layout; scale: number } | null = null;
  for (const direction of directions) {
    const layout = createLayout(blockNodes, blockEdges, direction, textWidth);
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
  edges: FlowEdge[];
  height: number;
  nodes: Node<FlowNodeData>[];
  width: number;
};

export type FlowEdgeData = {
  labelHeight: number;
  labelWidth: number;
  labelX: number;
  labelY: number;
  points: XYPosition[];
};

export type FlowEdge = Edge<FlowEdgeData, "nebula">;

export type TextWidth = (text: string, fontSize: number) => number;

function createLayout(
  blockNodes: Record<string, unknown>[],
  blockEdges: Record<string, unknown>[],
  direction: "LR" | "TB",
  textWidth: TextWidth,
): Layout {
  const graph = new dagre.graphlib.Graph({ multigraph: true });
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({
    edgesep: 28,
    marginx: 24,
    marginy: 24,
    nodesep: 48,
    rankdir: direction,
    ranksep: 80,
  });
  const wrappedLabels = new Map<string, string[]>();
  for (const node of blockNodes) {
    const id = optionalString(node, "id");
    if (id !== undefined) {
      const lines = wrapLabel(optionalString(node, "label") ?? id, textWidth);
      wrappedLabels.set(id, lines);
      graph.setNode(id, {
        height: nodeHeight(lines),
        width: NODE_WIDTH,
      });
    }
  }
  for (const [index, edge] of blockEdges.entries()) {
    const source = optionalString(edge, "source");
    const target = optionalString(edge, "target");
    if (source === undefined || target === undefined) continue;
    const label = optionalString(edge, "label");
    const labelWidth = label === undefined ? 0 : textWidth(label, 12) + 12;
    graph.setEdge(
      source,
      target,
      label === undefined ? {} : { height: EDGE_LABEL_HEIGHT, width: labelWidth },
      `edge-${index}`,
    );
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
      const lines = wrappedLabels.get(id) ?? [id];
      const height = nodeHeight(lines);
      const style = optionalString(node, "style");
      return [
        {
          data: {
            direction,
            label: optionalString(node, "label") ?? id,
            lines,
            style: style === "highlight" || style === "muted" ? style : "default",
          },
          id,
          position: {
            x: position.x - NODE_WIDTH / 2,
            y: position.y - height / 2,
          },
          style: { height, width: NODE_WIDTH },
          type: "nebula",
        },
      ];
    }),
    edges: blockEdges.flatMap((edge, index) => {
      const source = optionalString(edge, "source");
      const target = optionalString(edge, "target");
      if (source === undefined || target === undefined) return [];
      const id = `edge-${index}`;
      const route = graph.edge({ name: id, v: source, w: target });
      const label = optionalString(edge, "label");
      const style = optionalString(edge, "style");
      return [
        {
          animated: style === "animated",
          data: {
            labelHeight: label === undefined ? 0 : EDGE_LABEL_HEIGHT,
            labelWidth: label === undefined ? 0 : textWidth(label, 12) + 12,
            labelX: route.x ?? midpoint(route.points).x,
            labelY: route.y ?? midpoint(route.points).y,
            points: route.points,
          },
          id,
          label,
          markerEnd: {
            color: "var(--fg-muted)",
            height: 16,
            type: MarkerType.ArrowClosed,
            width: 16,
          },
          source,
          style:
            style === "dashed"
              ? { stroke: "var(--fg-muted)", strokeDasharray: "5 4" }
              : { stroke: "var(--fg-muted)" },
          target,
          type: "nebula",
        },
      ];
    }),
  };
}

function nodeHeight(lines: string[]): number {
  return Math.max(NODE_HEIGHT, NODE_VERTICAL_PADDING + lines.length * NODE_LINE_HEIGHT);
}

function midpoint(points: XYPosition[]): XYPosition {
  return points[Math.floor(points.length / 2)] ?? { x: 0, y: 0 };
}

function conservativeTextWidth(text: string, fontSize: number): number {
  return Array.from(text).length * fontSize;
}

function wrapLabel(label: string, textWidth: TextWidth): string[] {
  return label.split("\n").flatMap((paragraph) => wrapLine(paragraph, textWidth));
}

function wrapLine(line: string, textWidth: TextWidth): string[] {
  let remaining = Array.from(line.trim());
  if (remaining.length === 0) return [""];

  const lines: string[] = [];
  while (remaining.length > 0) {
    let end = 1;
    while (
      end <= remaining.length &&
      textWidth(remaining.slice(0, end).join(""), 14) <= NODE_CONTENT_WIDTH
    ) {
      end += 1;
    }

    let take = Math.max(1, end - 1);
    if (take < remaining.length) {
      const lastSpace = remaining.slice(0, take).findLastIndex((character) => /\s/.test(character));
      if (lastSpace > 0) take = lastSpace + 1;
    }
    lines.push(remaining.slice(0, take).join(""));
    remaining = remaining.slice(take);
    while (remaining.length > 0 && /\s/.test(remaining[0])) remaining.shift();
  }
  return lines;
}
