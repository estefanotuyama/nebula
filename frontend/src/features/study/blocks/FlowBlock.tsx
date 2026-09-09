import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import "@xyflow/react/dist/style.css";

import {
  BaseEdge,
  Background,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  type EdgeProps,
} from "@xyflow/react";

import type { CanvasBlock } from "../types";
import { VISUAL_BREAKOUT_WIDE } from "./containers";
import { optionalString, records } from "./payload";
import {
  FRAME_PADDING_EACH_SIDE,
  planFlow,
  type FlowEdge,
  type FlowNodeData,
  type TextWidth,
} from "./flowLayout";
import { BlockTitle } from "./typography";

type FlowBlockProps = {
  block: CanvasBlock;
};

export function FlowBlock({ block }: FlowBlockProps) {
  const title = optionalString(block.payload, "title");
  const nodes = records(block.payload.nodes);
  const edges = records(block.payload.edges);
  const frame = useRef<HTMLDivElement>(null);
  const [paneWidth, setPaneWidth] = useState<number | null>(null);
  const textWidth = useMemo(createBrowserTextWidth, []);

  // Measure the resizable canvas before paint so the chosen flow layout does not jump.
  useLayoutEffect(() => {
    const element = frame.current;
    if (element === null) {
      return;
    }
    setPaneWidth(element.clientWidth);
    if (typeof ResizeObserver === "undefined") {
      return;
    }
    const observer = new ResizeObserver(([entry]) => {
      setPaneWidth(entry.contentRect.width);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const plan = useMemo(
    () =>
      paneWidth === null
        ? null
        : planFlow(nodes, edges, optionalString(block.payload, "flow_type"), paneWidth, textWidth),
    [edges, nodes, block.payload, paneWidth, textWidth],
  );

  return (
    <section>
      <BlockTitle className="mb-3">{title}</BlockTitle>
      <div className={VISUAL_BREAKOUT_WIDE} ref={frame}>
        {plan === null || plan.kind === "summary" ? (
          <div className="mx-auto w-full max-w-lg">
            <FlowSummary edges={edges} nodes={nodes} />
          </div>
        ) : (
          <div
            className="mx-auto max-w-full overflow-hidden rounded-lg border border-edge bg-bg-elev"
            style={{ height: `${plan.frameHeight}px`, width: `${plan.frameWidth}px` }}
          >
            <ReactFlowProvider>
              <ReactFlow
                edges={plan.edges}
                // Non-interactive nodes and edges must not add keyboard stops.
                edgesFocusable={false}
                edgeTypes={edgeTypes}
                nodes={plan.nodes}
                nodeTypes={nodeTypes}
                nodesConnectable={false}
                nodesDraggable={false}
                nodesFocusable={false}
                // The lesson owns wheel and drag gestures; the diagram is not an interactive viewport.
                panOnDrag={false}
                preventScrolling={false}
                proOptions={{ hideAttribution: true }}
                viewport={{
                  x: FRAME_PADDING_EACH_SIDE,
                  y: FRAME_PADDING_EACH_SIDE,
                  zoom: plan.scale,
                }}
                zoomOnDoubleClick={false}
                zoomOnPinch={false}
                zoomOnScroll={false}
              >
                <Background color="var(--edge-faint)" />
              </ReactFlow>
            </ReactFlowProvider>
          </div>
        )}
      </div>
    </section>
  );
}

function FlowSummary({
  edges,
  nodes,
}: {
  edges: Record<string, unknown>[];
  nodes: Record<string, unknown>[];
}) {
  const labels = new Map<string, string>();
  for (const node of nodes) {
    const id = optionalString(node, "id");
    if (id !== undefined) {
      labels.set(id, optionalString(node, "label") ?? id);
    }
  }
  const relations = edges.flatMap((edge) => {
    const sourceId = optionalString(edge, "source");
    const targetId = optionalString(edge, "target");
    if (sourceId === undefined || targetId === undefined) {
      return [];
    }
    return [
      {
        label: optionalString(edge, "label"),
        source: labels.get(sourceId) ?? sourceId,
        target: labels.get(targetId) ?? targetId,
      },
    ];
  });

  return (
    <ul
      aria-label="Flow relationships"
      className="space-y-2 rounded-lg bg-surface px-4 py-3 text-sm text-fg-secondary"
    >
      {relations.length === 0
        ? nodes.map((node, index) => (
            <li className="leading-relaxed" key={index}>
              {optionalString(node, "label") ?? optionalString(node, "id")}
            </li>
          ))
        : relations.map((relation, index) => (
            <li
              aria-label={`${relation.source} leads to ${relation.target}${relation.label === undefined ? "" : `: ${relation.label}`}`}
              className="leading-relaxed"
              key={index}
            >
              <span>{relation.source}</span> <span aria-hidden="true">→</span>{" "}
              <span>{relation.target}</span>
              {relation.label === undefined ? null : (
                <span className="text-fg-muted"> — {relation.label}</span>
              )}
            </li>
          ))}
    </ul>
  );
}

const FlowNode = memo(function FlowNode({ data }: { data: FlowNodeData }) {
  const tone =
    data.style === "highlight"
      ? "bg-brand-soft text-fg"
      : data.style === "muted"
        ? "bg-surface text-fg-muted"
        : "bg-surface-2 text-fg-secondary";
  const topDown = data.direction === "TB";
  return (
    <>
      <Handle
        className="!opacity-0"
        position={topDown ? Position.Top : Position.Left}
        type="target"
      />
      <div
        aria-label={data.label}
        className={`flex h-full w-full flex-col items-center justify-center rounded-md border border-edge px-3 py-2 text-center text-sm leading-5 ${tone}`}
        role="group"
      >
        {data.lines.map((line, index) => (
          <span aria-hidden="true" className="whitespace-nowrap" key={index}>
            {line}
          </span>
        ))}
      </div>
      <Handle
        className="!opacity-0"
        position={topDown ? Position.Bottom : Position.Right}
        type="source"
      />
    </>
  );
});

const nodeTypes = { nebula: FlowNode };

function RoutedFlowEdge({ data, label, markerEnd, style }: EdgeProps<FlowEdge>) {
  if (data === undefined || data.points.length < 2) {
    return null;
  }

  const path = data.points.map(({ x, y }, index) => `${index === 0 ? "M" : "L"} ${x} ${y}`).join(" ");
  return (
    <BaseEdge
      label={label}
      labelBgBorderRadius={4}
      labelBgPadding={[4, 2]}
      labelBgStyle={{ fill: "var(--bg-elev)" }}
      labelShowBg
      labelStyle={{ fill: "var(--fg-muted)", fontSize: 12 }}
      labelX={data.labelX}
      labelY={data.labelY}
      markerEnd={markerEnd}
      path={path}
      style={style}
    />
  );
}

const edgeTypes = { nebula: RoutedFlowEdge };

function createBrowserTextWidth(): TextWidth | undefined {
  if (typeof document === "undefined" || typeof CanvasRenderingContext2D === "undefined") {
    return undefined;
  }
  const context = document.createElement("canvas").getContext("2d");
  if (context === null) return undefined;
  const fontFamily = getComputedStyle(document.body).fontFamily;
  return (text, fontSize) => {
    context.font = `${fontSize}px ${fontFamily}`;
    return context.measureText(text).width;
  };
}
