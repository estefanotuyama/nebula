import { memo, type ComponentType } from "react";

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
  interaction?: InteractionProjection;
  onPinBlock?: (blockId: string) => void;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan?: (planId: string, version: number) => Promise<void>;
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
    interaction,
    onPinBlock,
    onSubmitInteraction,
    onAcceptPlan,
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
      if (block.type === "illustration") {
        return <IllustrationBlock block={block} />;
      }
      return (
        <div
          role="alert"
          className="rounded-lg border border-warning bg-warning-soft px-4 py-3 text-warning"
        >
          This block could not be produced.
        </div>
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
        className="cursor-pointer space-y-3"
        data-block-id={block.id}
        onClick={() => onPinBlock?.(block.id)}
      >
        {block.status === "degraded" ? (
          <div
            role="alert"
            className="rounded-md bg-warning-soft px-3 py-2 text-sm text-warning"
          >
            Couldn’t produce the illustration — showing a structured fallback.
          </div>
        ) : null}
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
    previous.interaction?.event_id === next.interaction?.event_id &&
    previous.interaction?.state === next.interaction?.state &&
    previous.onPinBlock === next.onPinBlock &&
    previous.onSubmitInteraction === next.onSubmitInteraction &&
    previous.onAcceptPlan === next.onAcceptPlan,
);
