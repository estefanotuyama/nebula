import { useEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { BlockRenderer } from "./BlockRenderer";
import { blockProvenance } from "../provenance";
import type {
  CanvasBlock,
  InteractionProjection,
  SourceStatusView,
  SubmitInteractionCommand,
} from "../types";

const DOCUMENT_SPINE = "mx-auto w-full max-w-2xl";

const SIBLING_GAP = "mt-6";
const SECTION_GAP = "mt-12";
const HEADING_GAP = "mt-3";
const ARRIVAL_STAGGER_MS = 140;

function revisionKey(block: CanvasBlock): string {
  return `${block.id}-${block.revision}`;
}

function gapAbove(block: CanvasBlock, previous: CanvasBlock | undefined): string | undefined {
  if (previous === undefined) {
    return undefined;
  }
  // A heading binds to the block that follows it, including a nested heading.
  if (previous.type === "heading") {
    return HEADING_GAP;
  }
  return block.type === "heading" ? SECTION_GAP : SIBLING_GAP;
}

type CanvasProps = {
  blocks: CanvasBlock[];
  /** Blocks present when the study loaded; they render at rest. Defaults to the blocks at mount. */
  loadedBlocks?: readonly CanvasBlock[];
  interactions: InteractionProjection[];
  /** Blocks a learner's message has already been about. */
  discussedBlockIds?: ReadonlySet<string | null>;
  sources: SourceStatusView[];
  showProvenance: boolean;
  onPinBlock: (blockId: string) => void;
  onSubmitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan?: (planId: string, version: number) => Promise<void>;
  pinnedBlockId: string | null;
};

export function Canvas({
  blocks,
  loadedBlocks,
  interactions,
  discussedBlockIds,
  sources,
  showProvenance,
  onPinBlock,
  onSubmitInteraction,
  onAcceptPlan,
  pinnedBlockId,
}: CanvasProps) {
  const [loaded] = useState(() => {
    const initial = loadedBlocks ?? blocks;
    return { ids: new Set(initial.map((block) => block.id)), keys: new Set(initial.map(revisionKey)) };
  });
  const seenIds = useRef(new Set<string>());
  let arrivals = 0;

  useEffect(() => {
    for (const block of blocks) {
      seenIds.current.add(block.id);
    }
  }, [blocks]);

  return (
    <section aria-label="Lesson canvas" className="lesson-canvas py-8 pl-10 pr-6 wrap-anywhere lg:pr-10">
      {blocks.map((block, index) => {
        const key = revisionKey(block);
        const arrived = !loaded.keys.has(key);
        // A block rises once, on its first appearance; a later revision gets at most a wash,
        // and an illustration's finished drawing fades in inside its own frame instead.
        const entrance: Entrance =
          !loaded.ids.has(block.id) && !seenIds.current.has(block.id)
            ? "new"
            : arrived && block.status !== "pending" && block.type !== "illustration"
              ? "revised"
              : null;
        // Blocks first rendered together enter as a staggered batch.
        const delayMs = entrance === "new" ? arrivals++ * ARRIVAL_STAGGER_MS : 0;
        return (
          <div
            className={cn(gapAbove(block, blocks[index - 1]), DOCUMENT_SPINE)}
            data-segment-block=""
            key={block.id}
          >
            {/* A revision remounts the block to replay its wash; an illustration stays mounted so its
                frame can ease from the placeholder to the drawing. */}
            <BlockEntrance
              delayMs={delayMs}
              entrance={entrance}
              key={block.type === "illustration" ? block.id : key}
            >
              <BlockRenderer
                arrived={arrived}
                block={block}
                discussed={discussedBlockIds?.has(block.id) ?? false}
                provenance={showProvenance ? blockProvenance(block, sources) : null}
                interaction={interactions.find(
                  (candidate) =>
                    candidate.block_id === block.id && candidate.block_revision === block.revision,
                )}
                onPinBlock={onPinBlock}
                onSubmitInteraction={onSubmitInteraction}
                onAcceptPlan={onAcceptPlan}
                pinned={block.id === pinnedBlockId}
              />
            </BlockEntrance>
          </div>
        );
      })}
    </section>
  );
}

type Entrance = "new" | "revised" | null;

// The entrance is fixed at mount; a later render must not retime or restart a running entrance.
function BlockEntrance({
  entrance,
  delayMs,
  children,
}: {
  entrance: Entrance;
  delayMs: number;
  children: ReactNode;
}) {
  const [mounted] = useState({ entrance, delayMs });
  if (mounted.entrance === null) {
    return children;
  }
  return (
    <div
      className={mounted.entrance === "new" ? "motion-arrive" : "motion-revise"}
      data-arrival={mounted.entrance}
      style={mounted.entrance === "new" ? { animationDelay: `${mounted.delayMs}ms` } : undefined}
    >
      {children}
    </div>
  );
}
