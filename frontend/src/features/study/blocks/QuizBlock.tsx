import { useState, type FormEvent } from "react";
import { Check, X } from "lucide-react";

import { PhraseMarkdown } from "@/components/Markdown";

import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";
import { optionalString } from "./payload";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type QuizBlockProps = {
  block: CanvasBlock;
  interaction?: InteractionProjection;
  onPinBlock?: (blockId: string) => void;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
};

type AnswerMark = "correct" | "chosen" | null;

export function QuizBlock({
  block,
  interaction,
  onPinBlock,
  onSubmitInteraction,
}: QuizBlockProps) {
  const [selected, setSelected] = useState("");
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
  const givenAnswer = answered ? optionalString(interaction.state, "answer") : undefined;
  // The served payload carries no answer key: the server grades and records one permanent attempt per
  // block revision, so the answer arrives on the graded projection, which exists only after the miss.
  const correctAnswer = answered ? optionalString(interaction.state, "correct_answer") : undefined;

  const submit = async (nextAnswer: string) => {
    setIsPending(true);
    setSubmitError(null);
    try {
      await onSubmitInteraction?.({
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

  // The server records one interaction per block revision permanently and a wrong answer cancels
  // any in-flight run, so choosing and committing are two deliberate acts: a click selects, and the
  // Check button spends the attempt. The stake is stated beside that button, because a rule the
  // learner only meets by breaking it is not a rule they were given.
  const staged = quizType === "fill_blank" ? answer.trim() : selected;
  const canSubmit = staged !== "" && !isPending && onSubmitInteraction !== undefined;

  const commit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (canSubmit) {
      void submit(quizType === "true_false" ? staged.toLowerCase() : staged);
    }
  };

  return (
    <section className="rounded-lg border border-brand-line bg-brand-soft px-5 py-4">
      <p className={`${BLOCK_EYEBROW} text-brand`}>Check yourself</p>
      <BlockTitle className="mt-2" id={`quiz-question-${block.id}`}>
        {question}
      </BlockTitle>
      {answered ? (
        <QuizFeedback
          correct={correct}
          explanation={explanation}
          rows={answerRows(options, correctAnswer, givenAnswer, correct)}
        />
      ) : quizType === "open" ? (
        <button
          className="mt-4 rounded-md border border-edge px-3 py-1.5 text-sm font-medium text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => onPinBlock?.(block.id)}
          type="button"
        >
          Answer in the chat
        </button>
      ) : (
        <form onSubmit={commit}>
          {quizType === "fill_blank" ? (
            <div className="mt-4">
              <label className="sr-only" htmlFor={`quiz-answer-${block.id}`}>Your answer</label>
              {/* The app's one control that is blank at rest, so the box is the only thing that says
                  a control is there -- which is what WCAG 1.4.11 holds to 3:1. Hence the fg ramp
                  (4.66:1) and not the edge ramp's 1.28:1; every other bordered control here is
                  identified by its label at 15-18:1 and keeps border-edge (UX.md 1.3). */}
              <input
                className="w-full rounded-md border border-fg-faint bg-bg px-3 py-2 text-sm text-fg outline-none focus-visible:ring-1 focus-visible:ring-ring"
                disabled={isPending || onSubmitInteraction === undefined}
                id={`quiz-answer-${block.id}`}
                onChange={(event) => setAnswer(event.target.value)}
                value={answer}
              />
            </div>
          ) : (
            <fieldset aria-labelledby={`quiz-question-${block.id}`} className="mt-4">
              <ul className="space-y-2">
                {options.map((option) => (
                  <li key={option}>
                    <label
                      className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors has-[:focus-visible]:ring-1 has-[:focus-visible]:ring-ring ${
                        selected === option
                          ? "bg-surface-2 text-fg"
                          : "bg-surface text-fg-secondary hover:bg-surface-2"
                      }`}
                    >
                      <input
                        checked={selected === option}
                        className="sr-only"
                        disabled={isPending || onSubmitInteraction === undefined}
                        name={`quiz-${block.id}`}
                        onChange={() => setSelected(option)}
                        type="radio"
                        value={option}
                      />
                      <span
                        aria-hidden="true"
                        className={`size-3.5 shrink-0 rounded-full border transition-colors ${
                          selected === option ? "border-fg bg-fg" : "border-fg-faint"
                        }`}
                      />
                      <span>
                        <PhraseMarkdown>{option}</PhraseMarkdown>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </fieldset>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <button
              aria-describedby={`quiz-stake-${block.id}`}
              className="rounded-md border border-edge px-3 py-1.5 text-sm font-medium text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:border-edge-faint disabled:text-fg-faint disabled:hover:bg-transparent"
              disabled={!canSubmit}
              type="submit"
            >
              Check
            </button>
            <p className="text-[13px] text-fg-muted" id={`quiz-stake-${block.id}`}>
              You get one attempt. The answer follows either way.
            </p>
          </div>
        </form>
      )}
      {isPending ? <p aria-busy="true" className="mt-3 text-sm text-fg-muted">Submitting answer…</p> : null}
      {submitError === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{submitError}</p>}
    </section>
  );
}

type AnswerRowView = { label: string; mark: AnswerMark };

// Retrieval practice without corrective feedback is the one thing the learning literature is
// unambiguous about, so a miss shows what was picked beside what was wanted, never just "Not quite".
function answerRows(
  options: string[],
  correctAnswer: string | undefined,
  givenAnswer: string | undefined,
  correct: boolean,
): AnswerRowView[] {
  if (options.length > 0) {
    return options.map((option) => ({
      label: option,
      mark: sameAnswer(option, correctAnswer)
        ? "correct"
        : sameAnswer(option, givenAnswer)
          ? "chosen"
          : null,
    }));
  }
  const missed: AnswerRowView[] =
    correct || givenAnswer === undefined ? [] : [{ label: givenAnswer, mark: "chosen" }];
  return correctAnswer === undefined
    ? missed
    : [...missed, { label: correctAnswer, mark: "correct" }];
}

// true_false submits "true"/"false" against options rendered as "True"/"False".
function sameAnswer(option: string, answer: string | undefined): boolean {
  return answer !== undefined && option.trim().toLowerCase() === answer.trim().toLowerCase();
}

type QuizFeedbackProps = {
  correct: boolean;
  explanation: string | undefined;
  rows: AnswerRowView[];
};

function QuizFeedback({ correct, explanation, rows }: QuizFeedbackProps) {
  return (
    <div
      className={`mt-4 rounded-md border px-4 py-3 text-sm ${
        correct
          ? "border-correct/40 bg-correct-soft motion-safe:animate-correct-pulse"
          : "border-warning/40 bg-warning-soft"
      }`}
      role="status"
    >
      <p
        className={`flex items-center gap-1.5 font-medium ${correct ? "text-correct" : "text-warning"}`}
      >
        {correct ? <Check aria-hidden="true" size={16} /> : <X aria-hidden="true" size={16} />}
        {correct ? "Correct" : "Not quite"}
      </p>
      {rows.length === 0 ? null : (
        <ul className="mt-3 space-y-1.5">
          {rows.map((row) => (
            <li
              className={`flex items-center justify-between gap-3 rounded-md px-3 py-2 ${
                row.mark === "correct"
                  ? "bg-correct-soft text-fg"
                  : row.mark === "chosen"
                    ? "bg-warning-soft text-fg"
                    : "text-fg-muted"
              }`}
              key={row.label}
            >
              <span>
                <PhraseMarkdown>{row.label}</PhraseMarkdown>
              </span>
              {row.mark === null ? null : (
                <span
                  className={`shrink-0 text-xs ${
                    row.mark === "correct" ? "text-correct" : "text-warning"
                  }`}
                >
                  {row.mark === "correct" ? "Correct answer" : "Your answer"}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {explanation === undefined ? null : (
        <p className="mt-3 text-fg-secondary">
          <PhraseMarkdown>{explanation}</PhraseMarkdown>
        </p>
      )}
    </div>
  );
}
