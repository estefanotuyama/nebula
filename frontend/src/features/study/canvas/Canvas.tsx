import { motion } from "framer-motion";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { BlockRenderer } from "./BlockRenderer";
import { blockProvenance } from "../provenance";
import type {
  CanvasBlock,
  InteractionProjection,
  SourceStatusView,
  SubmitInteractionCommand,
} from "../types";

type CanvasProps = {
  blocks: CanvasBlock[];
  interactions: InteractionProjection[];
  sources: SourceStatusView[];
  showProvenance: boolean;
  onPinBlock: (blockId: string) => void;
  onSubmitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan: (planId: string, version: number) => Promise<void>;
};

export function Canvas({
  blocks,
  interactions,
  sources,
  showProvenance,
  onPinBlock,
  onSubmitInteraction,
  onAcceptPlan,
}: CanvasProps) {
  const initialBlockRevisions = useRef(
    new Set(blocks.map((block) => `${block.id}-${block.revision}`)),
  );

  return (
    // wrap-anywhere is inherited by every block below. Only TextBlock and CalloutBlock render
    // through InlineMarkdown, so the other seventeen renderers emit raw strings with no wrap guard
    // and a long unbroken token from a real model response overflows its box. Setting it once here
    // covers the whole catalog, including block types added later.
    //
    // The left padding is the block gutter: BlockRenderer hangs each block's actions 36px into it,
    // and the canvas pane clips horizontal overflow, so it never drops below that.
    <section
      aria-label="Lesson canvas"
      className="space-y-6 py-8 pl-10 pr-6 wrap-anywhere lg:pr-10"
    >
      {blocks.map((block) => {
        const revisionKey = `${block.id}-${block.revision}`;
        return (
          <motion.div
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
              />
            </BlockEntrance>
          </motion.div>
        );
      })}
    </section>
  );
}

// The entrance is CSS-driven, never a Motion tween: the resting opacity/transform is the default
// inline style, so a block stays visible even when no animation frame ever runs (hidden tab, where
// rAF is suspended). A timer — not requestAnimationFrame — clears the one-off entrance offset.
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
