import { MessageSquarePlus, TriangleAlert } from "lucide-react";
import { memo, type ComponentType, type ReactNode } from "react";

import { CalloutBlock } from "../blocks/CalloutBlock";
import { AnalogyBlock } from "../blocks/AnalogyBlock";
import { ChartBlock } from "../blocks/ChartBlock";
import { ComparisonBlock } from "../blocks/ComparisonBlock";
import { CodeBlock } from "../blocks/CodeBlock";
import { FlowBlock } from "../blocks/FlowBlock";
import { FormulaBlock } from "../blocks/FormulaBlock";
import { HeadingBlock } from "../blocks/HeadingBlock";
import { IllustrationBlock } from "../blocks/IllustrationBlock";
import { ImageBlock } from "../blocks/ImageBlock";
import { KeyPointsBlock } from "../blocks/KeyPointsBlock";
import { MisconceptionBlock } from "../blocks/MisconceptionBlock";
import { PlanBlock } from "../blocks/PlanBlock";
import { PredictRevealBlock } from "../blocks/PredictRevealBlock";
import { QuizBlock } from "../blocks/QuizBlock";
import { TableBlock } from "../blocks/TableBlock";
import { TextBlock } from "../blocks/TextBlock";
import { TimelineBlock } from "../blocks/TimelineBlock";
import { WorkedExampleBlock } from "../blocks/WorkedExampleBlock";
import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";

type BlockRendererProps = {
  block: CanvasBlock;
  provenance?: string | null;
  interaction?: InteractionProjection;
  onPinBlock?: (blockId: string) => void;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan?: (planId: string, version: number) => Promise<void>;
  pinned?: boolean;
};

const blockRenderers: Record<string, ComponentType<BlockRendererProps>> = {
  heading: HeadingBlock,
  text: TextBlock,
  callout: CalloutBlock,
  key_points: KeyPointsBlock,
  table: TableBlock,
  comparison: ComparisonBlock,
  timeline: TimelineBlock,
  chart: ChartBlock,
  formula: FormulaBlock,
  code: CodeBlock,
  image: ImageBlock,
  flow: FlowBlock,
  illustration: IllustrationBlock,
  quiz: QuizBlock,
  predict_reveal: PredictRevealBlock,
  worked_example: WorkedExampleBlock,
  misconception: MisconceptionBlock,
  analogy: AnalogyBlock,
  plan: PlanBlock,
};

export const BlockRenderer = memo(
  function BlockRenderer({
    block,
    provenance = null,
    interaction,
    onPinBlock,
    onSubmitInteraction,
    onAcceptPlan,
    pinned = false,
  }: BlockRendererProps) {
    if (block.status === "pending") {
      if (block.type === "illustration") {
        return <IllustrationBlock block={block} />;
      }
      return (
        <div
          aria-busy="true"
          className="h-28 animate-pulse rounded-lg bg-surface"
        />
      );
    }
    if (block.status === "failed") {
      return (
        <SystemFailure>
          {block.type === "illustration"
            ? "Couldn’t produce the illustration."
            : "This block could not be produced."}
        </SystemFailure>
      );
    }

    const Renderer = blockRenderers[block.type];
    if (Renderer === undefined) {
      return (
        <div className="rounded-lg bg-surface px-4 py-3 text-fg-muted">
          Unsupported block: {block.type}
        </div>
      );
    }

    return (
      <div
        className="contextual-block relative space-y-3 rounded-lg outline-1 outline-offset-4 outline-transparent transition-[outline-color] hover:outline-edge"
        data-block-id={block.id}
        data-pinned={pinned ? "true" : undefined}
      >
        {onPinBlock === undefined ? null : (
          <BlockActions blockId={block.id} onPinBlock={onPinBlock} />
        )}
        {block.status === "degraded" ? (
          <SystemFailure>
            Couldn’t produce the illustration — showing a structured fallback.
          </SystemFailure>
        ) : null}
        {provenance === null ? null : (
          <p className="text-xs text-fg-muted">{provenance}</p>
        )}
        <Renderer
          block={block}
          interaction={interaction}
          onPinBlock={onPinBlock}
          onSubmitInteraction={onSubmitInteraction}
          onAcceptPlan={onAcceptPlan}
        />
      </div>
    );
  },
  (previous, next) =>
    previous.block.id === next.block.id &&
    previous.block.revision === next.block.revision &&
    previous.provenance === next.provenance &&
    previous.interaction?.event_id === next.interaction?.event_id &&
    previous.interaction?.state === next.interaction?.state &&
    previous.pinned === next.pinned &&
    previous.onPinBlock === next.onPinBlock &&
    previous.onSubmitInteraction === next.onSubmitInteraction &&
    previous.onAcceptPlan === next.onAcceptPlan,
);

// A block that could not be produced and a misconception the lesson raises on purpose used to be the
// same amber card. This one is chrome: it says the software broke, so it sits on the surface ramp
// with warning left on the mark alone, and the mark is an icon as well as a hue so the difference
// survives colour vision deficiency.
function SystemFailure({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-lg border border-edge bg-surface px-4 py-3 text-sm text-fg-secondary"
    >
      <TriangleAlert aria-hidden="true" className="mt-0.5 shrink-0 text-warning" size={16} />
      <span>{children}</span>
    </div>
  );
}

// A control set rather than a single button: `revise_canvas` ships unconnected today, and a second
// gutter action has to drop in here without re-laying out the block. The gutter is the canvas's left
// padding (Canvas.tsx keeps it at least this wide), so nothing here may exceed 36px of width.
function BlockActions({
  blockId,
  onPinBlock,
}: {
  blockId: string;
  onPinBlock: (blockId: string) => void;
}) {
  return (
    <div className="absolute right-full top-0 flex flex-col gap-1 pr-2">
      <button
        aria-label="Ask about this"
        className="contextual-block-action flex size-7 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg"
        onClick={() => onPinBlock(blockId)}
        // It stays out of the sequential highway: a taught canvas can put a dozen of these ahead
        // of Check. Left/Right from the canvas pane reaches and reveals it.
        tabIndex={-1}
        title="Ask about this"
        type="button"
      >
        <MessageSquarePlus aria-hidden="true" size={16} />
      </button>
    </div>
  );
}
