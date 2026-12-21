import { MessageSquarePlus, TriangleAlert } from "lucide-react";
import { memo, type ComponentType, type ReactNode } from "react";

import { NebulaMark } from "@/components/NebulaMark";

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
  /** This revision arrived during the session rather than with the loaded study. */
  arrived?: boolean;
  /** A learner's message has already been about this block. */
  discussed?: boolean;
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
    arrived = false,
    discussed = false,
    provenance = null,
    interaction,
    onPinBlock,
    onSubmitInteraction,
    onAcceptPlan,
    pinned = false,
  }: BlockRendererProps) {
    if (block.status === "pending" && block.type !== "illustration") {
      return (
        <div
          aria-busy="true"
          className="flex h-28 items-center justify-center rounded-xl bg-surface text-fg-muted"
        >
          <NebulaMark mode="composing" size={20} />
        </div>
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
        <div className="rounded-xl bg-surface px-4 py-3 text-fg-muted">
          Unsupported block: {block.type}
        </div>
      );
    }

    // A first drawing keeps this tree when it lands, so its frame can ease to the drawing's height.
    // Until then there is nothing to ask about.
    const undrawn = block.status === "pending" && !block.payload.svg;

    return (
      <div
        className="contextual-block relative space-y-3 rounded-lg"
        data-block-id={undrawn ? undefined : block.id}
        data-pinned={pinned ? "true" : undefined}
      >
        {onPinBlock === undefined || undrawn ? null : (
          <BlockActions blockId={block.id} onPinBlock={onPinBlock} />
        )}
        {block.status === "degraded" ? (
          <SystemFailure>
            {block.type === "illustration"
              ? "Couldn’t update the illustration — showing the previous drawing."
              : "Couldn’t produce the illustration — showing a structured fallback."}
          </SystemFailure>
        ) : null}
        {provenance === null || undrawn ? null : (
          <p className="text-xs text-fg-muted">{provenance}</p>
        )}
        <Renderer
          arrived={arrived}
          block={block}
          discussed={discussed}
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
    previous.arrived === next.arrived &&
    previous.discussed === next.discussed &&
    previous.provenance === next.provenance &&
    previous.interaction?.event_id === next.interaction?.event_id &&
    previous.interaction?.state === next.interaction?.state &&
    previous.pinned === next.pinned &&
    previous.onPinBlock === next.onPinBlock &&
    previous.onSubmitInteraction === next.onSubmitInteraction &&
    previous.onAcceptPlan === next.onAcceptPlan,
);

// System failures use an icon as well as color to remain distinguishable from lesson content.
function SystemFailure({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-xl border border-edge bg-surface px-4 py-3 text-sm text-fg-secondary"
    >
      <TriangleAlert aria-hidden="true" className="mt-0.5 shrink-0 text-warning" size={16} />
      <span>{children}</span>
    </div>
  );
}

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
        // Canvas arrow navigation reaches this action outside sequential tab order.
        tabIndex={-1}
        title="Ask about this"
        type="button"
      >
        <MessageSquarePlus aria-hidden="true" size={16} />
      </button>
    </div>
  );
}
