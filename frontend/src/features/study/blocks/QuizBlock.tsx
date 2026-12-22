import { useState, type FormEvent } from "react";
import { Check, X } from "lucide-react";

import { PhraseMarkdown } from "@/components/Markdown";
import { NebulaMark } from "@/components/NebulaMark";
import { cn } from "@/lib/utils";

import type {
  CanvasBlock,
  InteractionProjection,
  SubmitInteractionCommand,
} from "../types";
import { optionalString } from "./payload";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type QuizBlockProps = {
  block: CanvasBlock;
  discussed?: boolean;
  interaction?: InteractionProjection;
  onPinBlock?: (blockId: string) => void;
  onSubmitInteraction?: (command: SubmitInteractionCommand) => Promise<void>;
};

type AnswerMark = "correct" | "chosen" | null;

export function QuizBlock({
  block,
  discussed = false,
  interaction,
  onPinBlock,
  onSubmitInteraction,
}: QuizBlockProps) {
  const [selected, setSelected] = useState("");
  const [answer, setAnswer] = useState("");
  // The verdict arrives after the request settles, so only a failure or a new revision frees the block.
  const [submittedRevision, setSubmittedRevision] = useState<number | null>(null);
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
  const isPending = !answered && submittedRevision === block.revision;
  // A verdict restored with the study renders at rest; only one that lands here animates.
  const [answeredOnMount] = useState(answered);
  const correct = answered && interaction.state.correct === true;
  const givenAnswer = answered ? optionalString(interaction.state, "answer") : undefined;
  // Only the graded projection may reveal the answer key.
  const correctAnswer = answered ? optionalString(interaction.state, "correct_answer") : undefined;

  const submit = async (nextAnswer: string) => {
    setSubmittedRevision(block.revision);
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
      setSubmittedRevision(null);
      setSubmitError("Your answer could not be submitted. Try again.");
    }
  };

  // Selection is reversible; Check commits the single durable attempt.
  const staged = quizType === "fill_blank" ? answer.trim() : selected;
  const canSubmit = staged !== "" && !isPending && onSubmitInteraction !== undefined;

  const commit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (canSubmit) {
      void submit(quizType === "true_false" ? staged.toLowerCase() : staged);
    }
  };

  return (
    <section className="rounded-xl border border-brand-line bg-brand-soft px-5 py-4">
      <p className={`${BLOCK_EYEBROW} text-brand`}>Check yourself</p>
      <BlockTitle className="mt-2" id={`quiz-question-${block.id}`}>
        {question}
      </BlockTitle>
      {answered ? (
        <QuizFeedback
          animate={!answeredOnMount}
          correct={correct}
          explanation={explanation}
          rows={answerRows(options, correctAnswer, givenAnswer, correct)}
        />
      ) : quizType === "open" ? (
        <button
          className="mt-4 rounded-full border border-edge px-3.5 py-1.5 text-sm font-medium text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => onPinBlock?.(block.id)}
          type="button"
        >
          {discussed ? "Continue in the chat" : "Answer in the chat"}
        </button>
      ) : (
        <form onSubmit={commit}>
          {quizType === "fill_blank" ? (
            <div className="mt-4">
              <label className="sr-only" htmlFor={`quiz-answer-${block.id}`}>Your answer</label>
              {/* The empty field needs a visible boundary independent of its hidden label. */}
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
                      className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors duration-200 ease-enter has-[:focus-visible]:ring-1 has-[:focus-visible]:ring-ring ${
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
                        className={`size-3.5 shrink-0 rounded-full border transition-colors duration-200 ease-enter ${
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
              className="rounded-full border border-edge px-3.5 py-1.5 text-sm font-medium text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:border-edge-faint disabled:text-fg-faint disabled:hover:bg-transparent"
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
      {isPending ? (
        <p aria-busy="true" className="mt-3 flex items-center gap-2 text-sm text-fg-muted">
          <NebulaMark mode="thinking" size={14} />
          Submitting answer…
        </p>
      ) : null}
      {submitError === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{submitError}</p>}
    </section>
  );
}

type AnswerRowView = { label: string; mark: AnswerMark };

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

function sameAnswer(option: string, answer: string | undefined): boolean {
  return answer !== undefined && option.trim().toLowerCase() === answer.trim().toLowerCase();
}

type QuizFeedbackProps = {
  animate: boolean;
  correct: boolean;
  explanation: string | undefined;
  rows: AnswerRowView[];
};

function QuizFeedback({ animate, correct, explanation, rows }: QuizFeedbackProps) {
  return (
    <div
      className={cn(
        "mt-4 rounded-md border px-4 py-3 text-sm",
        correct ? "border-correct/40 bg-correct-soft" : "border-warning/40 bg-warning-soft",
        animate && (correct ? "motion-ping" : "motion-shake"),
      )}
      data-verdict-arrival={animate ? "live" : undefined}
      role="status"
    >
      <p
        className={`flex items-center gap-1.5 font-medium ${correct ? "text-correct" : "text-warning"}`}
      >
        {correct ? (
          <Check aria-hidden="true" className={animate ? "motion-pop-in" : undefined} size={16} />
        ) : (
          <X aria-hidden="true" size={16} />
        )}
        {correct ? "Correct" : "Not quite"}
      </p>
      {rows.length === 0 ? null : (
        // The answer key is corrective feedback: its entrance moves it but never hides it.
        <ul className={cn("mt-3 space-y-1.5", animate && !correct && "motion-slide-in")}>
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
