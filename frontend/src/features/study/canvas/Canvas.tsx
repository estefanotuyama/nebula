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

// The column is chosen for text-sm, the app's smallest and most-used prose size, since that is what
// runs the most characters at any given width: measured at 1440x900 with the rail at its 35%
// default, 32rem puts 14px card text at 71 characters, a 16px key point at 61 and an 18px lead at
// 60, against 87 / 66 / 106 with no cap. The rail's 50% maximum was the only way to a readable line
// before this, and it costs the lesson half the screen, so the rail was never the fix.
const PROSE_MEASURE = "mx-auto w-full max-w-lg";

// A measure is a rule about reading a line of prose left to right, so it governs prose and nothing
// else. These block types lay out horizontally instead — columns, a plotted area, a drawn graph,
// display math, code lines, a picture — and narrowing them costs legibility rather than buying it:
// planFlow already degrades a diagram to a text summary when the pane cannot hold it above
// LEGIBLE_SCALE, and 32rem would push graphs that render today over that edge. The pane is their
// ceiling, not their box: a table still uses the width it has, a picture sizes to its drawing so
// it is never stretched to fill the track and never squeezed into the measure.
const FULL_BLEED_TYPES = new Set([
  "chart",
  "code",
  "comparison",
  "flow",
  "formula",
  "image",
  "illustration",
  "misconception",
  "table",
  "timeline",
]);

// The measure above is a rule about the horizontal axis; this is the vertical one, and until now
// there was none. A flat 24px ran between every pair of blocks, so one value was the paragraph gap,
// the section gap and the heading gap at once — while a paragraph's own leading is 29.25px, which
// left the largest type in the product separated from the section it opens by *less* air than sits
// between two lines of prose. Canvas markdown is inline-only, so every text block is exactly one
// paragraph and there is nowhere else for the distinction to live.
//
// Three values on a 1:2:4 ratio, and one rule picks between them: the space above a block says what
// that block belongs to.
const SIBLING_GAP = "mt-6"; // 24px — two blocks in the same passage; the gap that already read right
const SECTION_GAP = "mt-12"; // 48px — a heading opens a section: twice the sibling gap, clear of the leading
const HEADING_GAP = "mt-3"; // 12px — the block a heading names, bound as tightly as a card's own parts

function gapAbove(block: CanvasBlock, previous: CanvasBlock | undefined): string | undefined {
  if (previous === undefined) {
    return undefined;
  }
  // A heading binds down to whatever follows it, another heading included: an h2 under an h1 is that
  // section's first part, not a second section opening 12px after the first.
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
    // wrap-anywhere is inherited by every block below. A long unbroken token from a real model
    // response overflows its box otherwise, and the fields that carry no markdown at all (a code
    // payload, a filename, a symbol) are exactly the ones that produce those tokens. Setting it once
    // here covers the whole catalog, including block types added later.
    //
    // The left padding is the block gutter: BlockRenderer hangs each block's actions 36px into it,
    // and the canvas pane clips horizontal overflow, so it never drops below that.
    <section aria-label="Lesson canvas" className="py-8 pl-10 pr-6 wrap-anywhere lg:pr-10">
      {blocks.map((block, index) => {
        const revisionKey = `${block.id}-${block.revision}`;
        return (
          <motion.div
            className={cn(
              gapAbove(block, blocks[index - 1]),
              FULL_BLEED_TYPES.has(block.type) ? undefined : PROSE_MEASURE,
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
