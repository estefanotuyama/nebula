import { motion } from "framer-motion";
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
  interactions: InteractionProjection[];
  sources: SourceStatusView[];
  showProvenance: boolean;
  onPinBlock: (blockId: string) => void;
  onSubmitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan?: (planId: string, version: number) => Promise<void>;
  pinnedBlockId: string | null;
};

export function Canvas({
  blocks,
  interactions,
  sources,
  showProvenance,
  onPinBlock,
  onSubmitInteraction,
  onAcceptPlan,
  pinnedBlockId,
}: CanvasProps) {
  const initialBlockRevisions = useRef(
    new Set(blocks.map((block) => `${block.id}-${block.revision}`)),
  );

  return (
    <section aria-label="Lesson canvas" className="lesson-canvas py-8 pl-10 pr-6 wrap-anywhere lg:pr-10">
      {blocks.map((block, index) => {
        const revisionKey = `${block.id}-${block.revision}`;
        return (
          <motion.div
            className={cn(
              gapAbove(block, blocks[index - 1]),
              DOCUMENT_SPINE,
            )}
            layout="position"
            key={block.id}
            transition={{ duration: 0.24, ease: "easeOut" }}
          >
            <BlockEntrance
              animateIn={!initialBlockRevisions.current.has(revisionKey)}
              key={revisionKey}
            >
              <BlockRenderer
                block={block}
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
          </motion.div>
        );
      })}
    </section>
  );
}

// Resting styles keep blocks visible when animation frames are suspended.
function BlockEntrance({ animateIn, children }: { animateIn: boolean; children: ReactNode }) {
  const [entering, setEntering] = useState(animateIn);

  useEffect(() => {
    if (!entering) {
      return;
    }
    const timer = window.setTimeout(() => setEntering(false), 20);
    return () => window.clearTimeout(timer);
  }, [entering]);

  return (
    <div
      className="transition-[opacity,transform] duration-[240ms] ease-out"
      style={{
        opacity: entering ? 0 : 1,
        transform: entering ? "translateY(12px)" : "translateY(0)",
      }}
    >
      {children}
    </div>
  );
}
