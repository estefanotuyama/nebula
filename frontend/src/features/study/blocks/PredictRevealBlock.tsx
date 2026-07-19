import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type PredictRevealBlockProps = {
  block: CanvasBlock;
};

export function PredictRevealBlock({ block }: PredictRevealBlockProps) {
  const question = optionalString(block.payload, "question") ?? "";
  const hint = optionalString(block.payload, "hint");
  const answer = optionalString(block.payload, "answer") ?? "";

  return (
    <section className="rounded-lg bg-surface px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-brand">
        Predict then reveal
      </p>
      <h3 className="mt-2 font-heading text-xl text-fg">{question}</h3>
      {hint === undefined ? null : (
        <p className="mt-3 text-sm italic text-fg-muted">Hint: {hint}</p>
      )}
      <div className="mt-4 rounded-md bg-bg-elev px-4 py-3 text-sm leading-relaxed text-fg-secondary">
        <span className="font-medium text-fg">Answer: </span>
        {answer}
      </div>
    </section>
  );
}
