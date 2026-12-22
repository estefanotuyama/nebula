import { useState, type MouseEvent } from "react";

import { PhraseMarkdown } from "@/components/Markdown";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";
import { BLOCK_CARD } from "./containers";
import { optionalString } from "./payload";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type PredictRevealBlockProps = {
  block: CanvasBlock;
  interaction?: InteractionProjection;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
};

export function PredictRevealBlock({
  block,
  interaction,
  onSubmitInteraction,
}: PredictRevealBlockProps) {
  // The reveal arrives after the request settles, so only a failure or a new revision frees the block.
  const [submittedRevision, setSubmittedRevision] = useState<number | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const question = optionalString(block.payload, "question") ?? "";
  const hint = optionalString(block.payload, "hint");
  const answer = optionalString(block.payload, "answer") ?? "";
  const revealed = interaction?.kind === "predict_reveal_flip" && interaction.state.revealed === true;
  const [revealedOnMount] = useState(revealed);
  const isPending = !revealed && submittedRevision === block.revision;

  const reveal = async (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (isPending || onSubmitInteraction === undefined) {
      return;
    }
    setSubmittedRevision(block.revision);
    setSubmitError(null);
    try {
      await onSubmitInteraction({
        event_id: crypto.randomUUID(),
        block_id: block.id,
        block_revision: block.revision,
        kind: "predict_reveal_flip",
        payload: {},
      });
    } catch {
      setSubmittedRevision(null);
      setSubmitError("The answer could not be revealed. Try again.");
    }
  };

  return (
    <section className={BLOCK_CARD}>
      <p className={`${BLOCK_EYEBROW} text-brand`}>Predict then reveal</p>
      <BlockTitle className="mt-2">{question}</BlockTitle>
      {hint === undefined ? null : (
        <p className="mt-3 text-sm italic text-fg-muted">
          Hint: <PhraseMarkdown>{hint}</PhraseMarkdown>
        </p>
      )}
      {revealed ? (
        <div
          className={cn(
            "mt-4 border-t border-edge-faint pt-4 text-sm leading-relaxed text-fg-secondary",
            !revealedOnMount && "motion-rise",
          )}
        >
          <span className="font-medium text-fg">Answer: </span>
          <PhraseMarkdown>{answer}</PhraseMarkdown>
        </div>
      ) : (
        <Button
          className="mt-4"
          disabled={isPending || onSubmitInteraction === undefined}
          onClick={reveal}
          surface="canvas"
        >
          Reveal answer
        </Button>
      )}
      {isPending ? <p aria-busy="true" className="mt-3 text-sm text-fg-muted">Revealing answer…</p> : null}
      {submitError === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{submitError}</p>}
    </section>
  );
}
