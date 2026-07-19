import { memo, type ComponentType } from "react";

import { CalloutBlock } from "../blocks/CalloutBlock";
import { CodeBlock } from "../blocks/CodeBlock";
import { HeadingBlock } from "../blocks/HeadingBlock";
import { KeyPointsBlock } from "../blocks/KeyPointsBlock";
import { TextBlock } from "../blocks/TextBlock";
import type { CanvasBlock } from "../types";

type BlockRendererProps = {
  block: CanvasBlock;
};

const starterRenderers: Record<string, ComponentType<BlockRendererProps>> = {
  heading: HeadingBlock,
  text: TextBlock,
  callout: CalloutBlock,
  key_points: KeyPointsBlock,
  code: CodeBlock,
};

export const BlockRenderer = memo(
  function BlockRenderer({ block }: BlockRendererProps) {
    if (block.status === "pending") {
      return <div aria-busy="true" className="h-28 animate-pulse rounded-lg bg-surface" />;
    }
    if (block.status === "failed") {
      return <div role="alert" className="rounded-lg border border-warning bg-warning-soft px-4 py-3 text-warning">This block could not be produced.</div>;
    }

    const Renderer = starterRenderers[block.type];
    if (Renderer === undefined) {
      return <div className="rounded-lg bg-surface px-4 py-3 text-fg-muted">Unsupported block: {block.type}</div>;
    }

    return (
      <div className="space-y-3" data-block-id={block.id}>
        {block.status === "degraded" ? (
          <div role="alert" className="rounded-md bg-warning-soft px-3 py-2 text-sm text-warning">
            Couldn’t produce the illustration — showing a structured fallback.
          </div>
        ) : null}
        <Renderer block={block} />
      </div>
    );
  },
  (previous, next) => previous.block.id === next.block.id && previous.block.revision === next.block.revision,
);
