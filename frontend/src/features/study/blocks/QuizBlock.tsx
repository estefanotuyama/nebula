import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type QuizBlockProps = {
  block: CanvasBlock;
};

export function QuizBlock({ block }: QuizBlockProps) {
  const question = optionalString(block.payload, "question") ?? "";
  const quizType = optionalString(block.payload, "quiz_type") ?? "open";
  const options =
    quizType === "true_false"
      ? ["True", "False"]
      : Array.isArray(block.payload.options)
        ? block.payload.options.filter(
            (value): value is string => typeof value === "string",
          )
        : [];

  return (
    <section className="rounded-lg border border-brand-line bg-brand-soft px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-brand">
        Check yourself
      </p>
      <h3 className="mt-2 font-heading text-xl text-fg">{question}</h3>
      {quizType === "open" ? (
        <p className="mt-3 text-sm text-fg-secondary">
          Answer this question in the chat.
        </p>
      ) : (
        <ul className="mt-4 space-y-2">
          {options.map((option, index) => (
            <li
              className="rounded-md bg-surface px-3 py-2 text-sm text-fg-secondary"
              key={index}
            >
              {option}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
