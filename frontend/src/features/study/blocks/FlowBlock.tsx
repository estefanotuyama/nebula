import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import "@xyflow/react/dist/style.css";

import {
  Background,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
} from "@xyflow/react";

import type { CanvasBlock } from "../types";
import { VISUAL_BREAKOUT_WIDE } from "./containers";
import { optionalString, records } from "./payload";
import {
  FRAME_PADDING_EACH_SIDE,
  LEGIBLE_SCALE,
  NODE_RENDER_WIDTH,
  planFlow,
  type FlowNodeData,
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

  // Measured, not assumed: the canvas pane is user-resizable, and the fit decision this feeds is
  // what keeps a diagram legible. Measuring in a layout effect settles it before paint, so the
  // frame never renders at one height and then jumps to another.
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
        : planFlow(nodes, edges, optionalString(block.payload, "flow_type"), paneWidth),
    [edges, nodes, block.payload, paneWidth],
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
          // The rule's one exception (blocks/containers.ts): this frame is filled from bg-elev, at the
          // canvas's own step, so there is no elevation to read and the hairline is its only boundary.
          <div
            className="mx-auto max-w-full overflow-hidden rounded-lg border border-edge bg-bg-elev"
            style={{ height: `${plan.frameHeight}px`, width: `${plan.frameWidth}px` }}
          >
            <ReactFlowProvider>
              <ReactFlow
                edges={plan.edges}
                // xyflow puts every node and edge in the tab order by default, so a six-node diagram
                // adds eleven focus stops reading "Edge from request to tutor". Nothing here is
                // actionable -- not draggable, not connectable -- so the stops are pure noise. The
                // nodes stay in the DOM and readable; they just stop being keyboard destinations.
                edgesFocusable={false}
                fitView
                // The floor is the point: below it the drawing is present but unreadable, and
                // planFlow has already chosen the summary rather than let that happen.
                fitViewOptions={{
                  maxZoom: 1,
                  minZoom: LEGIBLE_SCALE,
                  padding: `${FRAME_PADDING_EACH_SIDE}px`,
                }}
                nodes={plan.nodes}
                nodeTypes={nodeTypes}
                nodesConnectable={false}
                nodesDraggable={false}
                nodesFocusable={false}
                // A diagram is a picture the lesson scrolls past, not a viewport the learner drives.
                // Measured at 1440x900: eight wheel notches over an 841x638 frame in a 928px pane took
                // the flow 0.977 -> 0.500 and left the canvas at scrollTop 1700, because xyflow calls
                // preventDefault on every wheel it handles. preventScrolling hands the wheel back to
                // the page; the zoom flags stop the gesture meaning anything here. Nothing needs
                // zooming: planFlow picks the scale and degrades to a summary when it cannot.
                panOnDrag={false}
                preventScrolling={false}
                proOptions={{ hideAttribution: true }}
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
        className={`rounded-md border border-edge px-3 py-2 text-center text-sm ${tone}`}
        style={{ width: `${NODE_RENDER_WIDTH}px` }}
      >
        {data.label}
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
