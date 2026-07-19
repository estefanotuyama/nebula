import { motion } from "framer-motion";
import { useRef } from "react";

import { BlockRenderer } from "./BlockRenderer";
import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";

type CanvasProps = {
  blocks: CanvasBlock[];
  interactions: InteractionProjection[];
  onPinBlock: (blockId: string) => void;
  onSubmitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  onAcceptPlan: (planId: string, version: number) => Promise<void>;
};

export function Canvas({
  blocks,
  interactions,
  onPinBlock,
  onSubmitInteraction,
  onAcceptPlan,
}: CanvasProps) {
  const initialBlockRevisions = useRef(
    new Set(blocks.map((block) => `${block.id}-${block.revision}`)),
  );

  return (
    <section
      aria-label="Lesson canvas"
      className="space-y-6 px-6 py-8 lg:px-10"
    >
      {blocks.map((block) => (
        <motion.div
          layout="position"
          key={block.id}
          transition={{ duration: 0.24, ease: "easeOut" }}
        >
          <motion.div
            animate={{ opacity: 1, y: 0 }}
            initial={
              initialBlockRevisions.current.has(`${block.id}-${block.revision}`)
                ? false
                : { opacity: 0, y: 12 }
            }
            key={`${block.id}-${block.revision}`}
            transition={{ duration: 0.24, ease: "easeOut" }}
          >
            <BlockRenderer
              block={block}
              interaction={interactions.find(
                (candidate) =>
                  candidate.block_id === block.id && candidate.block_revision === block.revision,
              )}
              onPinBlock={onPinBlock}
              onSubmitInteraction={onSubmitInteraction}
              onAcceptPlan={onAcceptPlan}
            />
          </motion.div>
        </motion.div>
      ))}
    </section>
  );
}
