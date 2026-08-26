import { useState, type MouseEvent } from "react";

import { PhraseMarkdown } from "@/components/Markdown";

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
  const [isPending, setIsPending] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const question = optionalString(block.payload, "question") ?? "";
  const hint = optionalString(block.payload, "hint");
  const answer = optionalString(block.payload, "answer") ?? "";
  const revealed = interaction?.kind === "predict_reveal_flip" && interaction.state.revealed === true;

  const reveal = async (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (isPending || onSubmitInteraction === undefined) {
      return;
    }
    setIsPending(true);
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
      setSubmitError("The answer could not be revealed. Try again.");
    } finally {
      setIsPending(false);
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
        <div className="mt-4 rounded-md bg-bg-elev px-4 py-3 text-sm leading-relaxed text-fg-secondary">
          <span className="font-medium text-fg">Answer: </span>
          <PhraseMarkdown>{answer}</PhraseMarkdown>
        </div>
      ) : (
        <button
          className="mt-4 rounded-md bg-brand px-3 py-2 text-sm font-medium text-bg-deep transition-colors hover:bg-brand-strong active:bg-fg-secondary disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:bg-brand"
          disabled={isPending || onSubmitInteraction === undefined}
          onClick={reveal}
          type="button"
        >
          Reveal answer
        </button>
      )}
      {isPending ? <p aria-busy="true" className="mt-3 text-sm text-fg-muted">Revealing answer…</p> : null}
      {submitError === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{submitError}</p>}
    </section>
  );
}
