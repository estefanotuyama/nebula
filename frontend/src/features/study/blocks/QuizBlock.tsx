import { useState, type FormEvent, type MouseEvent } from "react";

import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";
import { optionalString } from "./payload";

type QuizBlockProps = {
  block: CanvasBlock;
  interaction?: InteractionProjection;
  onPinBlock?: (blockId: string) => void;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
};

export function QuizBlock({
  block,
  interaction,
  onPinBlock,
  onSubmitInteraction,
}: QuizBlockProps) {
  const [answer, setAnswer] = useState("");
  const [isPending, setIsPending] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const question = optionalString(block.payload, "question") ?? "";
  const quizType = optionalString(block.payload, "quiz_type") ?? "open";
  const explanation = optionalString(block.payload, "explanation");
  const options =
    quizType === "true_false"
      ? ["True", "False"]
      : Array.isArray(block.payload.options)
        ? block.payload.options.filter(
            (value): value is string => typeof value === "string",
          )
        : [];
  const answered = interaction?.kind === "quiz_answer";
  const correct = answered && interaction.state.correct === true;

  const submit = async (nextAnswer: string) => {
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
        kind: "quiz_answer",
        payload: { answer: nextAnswer },
      });
    } catch {
      setSubmitError("Your answer could not be submitted. Try again.");
    } finally {
      setIsPending(false);
    }
  };

  const submitChoice = (event: MouseEvent<HTMLButtonElement>, choice: string) => {
    event.stopPropagation();
    void submit(quizType === "true_false" ? choice.toLowerCase() : choice);
  };

  const submitFillBlank = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    event.stopPropagation();
    const trimmed = answer.trim();
    if (trimmed) {
      void submit(trimmed);
    }
  };

  return (
    <section className="rounded-lg border border-brand-line bg-brand-soft px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-brand">
        Check yourself
      </p>
      <h3 className="mt-2 font-heading text-xl text-fg">{question}</h3>
      {answered ? (
        <div className="mt-4 rounded-md bg-bg-elev px-4 py-3 text-sm text-fg-secondary">
          <p className="font-medium text-fg">{correct ? "Correct" : "Not quite"}</p>
          {explanation === undefined ? null : <p className="mt-2">{explanation}</p>}
        </div>
      ) : quizType === "open" ? (
        <button
          className="mt-3 text-sm text-brand hover:text-fg"
          onClick={(event) => {
            event.stopPropagation();
            onPinBlock?.(block.id);
          }}
          type="button"
        >
          Answer this question in the chat.
        </button>
      ) : quizType === "fill_blank" ? (
        <form className="mt-4 flex gap-2" onSubmit={submitFillBlank}>
          <label className="sr-only" htmlFor={`quiz-answer-${block.id}`}>Your answer</label>
          <input
            className="min-w-0 flex-1 rounded-md border border-edge bg-bg px-3 py-2 text-sm text-fg outline-none focus:border-brand-line"
            disabled={isPending || onSubmitInteraction === undefined}
            id={`quiz-answer-${block.id}`}
            onChange={(event) => setAnswer(event.target.value)}
            onClick={(event) => event.stopPropagation()}
            value={answer}
          />
          <button
            className="rounded-md bg-brand px-3 py-2 text-sm font-medium text-brand-fg disabled:opacity-60"
            disabled={isPending || !answer.trim() || onSubmitInteraction === undefined}
            onClick={(event) => event.stopPropagation()}
            type="submit"
          >
            Submit
          </button>
        </form>
      ) : (
        <ul className="mt-4 space-y-2">
          {options.map((option) => (
            <li key={option}>
              <button
                className="w-full rounded-md bg-surface px-3 py-2 text-left text-sm text-fg-secondary hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={isPending || onSubmitInteraction === undefined}
                onClick={(event) => submitChoice(event, option)}
                type="button"
              >
                {option}
              </button>
            </li>
          ))}
        </ul>
      )}
      {isPending ? <p aria-busy="true" className="mt-3 text-sm text-fg-muted">Submitting answer…</p> : null}
      {submitError === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{submitError}</p>}
    </section>
  );
}
