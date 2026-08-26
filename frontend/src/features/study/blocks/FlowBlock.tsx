import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import "@xyflow/react/dist/style.css";

import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
} from "@xyflow/react";

import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";
import {
  FRAME_PADDING_EACH_SIDE,
  LEGIBLE_SCALE,
  NODE_RENDER_WIDTH,
  planFlow,
  type FlowNodeData,
} from "./flowLayout";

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
    <section ref={frame}>
      {title === undefined ? null : (
        <h3 className="mb-3 font-heading text-2xl text-fg">
          <PhraseMarkdown>{title}</PhraseMarkdown>
        </h3>
      )}
      {plan === null || plan.kind === "summary" ? (
        <FlowSummary nodes={nodes} />
      ) : (
        <div
          className="w-full overflow-hidden rounded-lg border border-edge bg-bg-elev"
          style={{ height: `${plan.frameHeight}px` }}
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
