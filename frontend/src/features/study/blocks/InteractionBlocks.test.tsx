import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { InteractionProjection, SubmitInteractionCommand } from "../types";
import { submitStudyInteraction } from "@/lib/api";
import { server } from "@/test/server";

import { PlanBlock } from "./PlanBlock";
import { PredictRevealBlock } from "./PredictRevealBlock";
import { QuizBlock } from "./QuizBlock";

const quizBlock = {
  id: "quiz-1",
  position: 0,
  type: "quiz",
  revision: 1,
  status: "active" as const,
  semantic_label: "Mutex quiz",
  payload: {
    question: "Which lock has one owner?",
    quiz_type: "multiple_choice",
    options: ["Mutex", "Semaphore"],
    explanation: "A mutex has one owner at a time.",
  },
  source_refs: [],
  degraded_from: null,
};

const predictionBlock = {
  id: "predict-1",
  position: 1,
  type: "predict_reveal",
  revision: 1,
  status: "active" as const,
  semantic_label: "Predict release",
  payload: {
    question: "What happens next?",
    answer: "The lock releases.",
  },
  source_refs: [],
  degraded_from: null,
};

const planBlock = {
  id: "plan-1",
  position: 2,
  type: "plan",
  revision: 1,
  status: "active" as const,
  semantic_label: "Learning plan",
  payload: {
    title: "Locks, end to end",
    status: "validated",
    plan_id: "plan-9",
    version: 1,
    items: [],
  },
  source_refs: [],
  degraded_from: null,
};

let response: Promise<unknown> = Promise.resolve();

function submit(command: SubmitInteractionCommand): Promise<void> {
  const request = submitStudyInteraction("study-1", command).then(() => undefined);
  response = request;
  return request;
}

/** Waits until the request has settled and the block has rendered what that changed. */
async function settled() {
  await act(async () => {
    await response;
  });
}

test("waits for the durable quiz acknowledgement before revealing feedback", async () => {
  let resolveResponse: (() => void) | undefined;
  server.use(
    http.post("/studies/study-1/interactions", async () => {
      await new Promise<void>((resolve) => {
        resolveResponse = resolve;
      });
      return HttpResponse.json({});
    }),
  );
  const { rerender } = render(
    <QuizBlock block={quizBlock} onSubmitInteraction={submit} />,
  );

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));

  expect(screen.getByText("Submitting answer…")).toHaveAttribute("aria-busy", "true");
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();
  await waitFor(() => expect(resolveResponse).toBeDefined());
  resolveResponse?.();
  await settled();
  // The verdict is a later event; until it lands the one attempt stays spent.
  expect(screen.getByRole("button", { name: "Check" })).toBeDisabled();
  expect(screen.getByText("Submitting answer…")).toBeInTheDocument();
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();

  rerender(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: true, answer: "Mutex" })}
      onSubmitInteraction={submit}
    />,
  );

  expect(screen.getByText("Correct")).toBeInTheDocument();
  expect(screen.queryByText("Submitting answer…")).not.toBeInTheDocument();
  expect(screen.getByText("A mutex has one owner at a time.")).toBeInTheDocument();
});

test("does not reveal a stale quiz submission", async () => {
  server.use(
    http.post(
      "/studies/study-1/interactions",
      () => HttpResponse.json({ code: "stale_block_revision" }, { status: 409 }),
    ),
  );
  render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("could not be submitted");
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Check" })).toBeEnabled();
});

test("a quiz the tutor rewrote can be answered again", async () => {
  const send = () => Promise.resolve();
  const { rerender } = render(<QuizBlock block={quizBlock} onSubmitInteraction={send} />);
  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));
  await act(async () => {});

  rerender(<QuizBlock block={{ ...quizBlock, revision: 2 }} onSubmitInteraction={send} />);

  expect(screen.getByRole("button", { name: "Check" })).toBeEnabled();
});

test("waits for the durable predict-reveal acknowledgement before showing the answer", async () => {
  server.use(
    http.post("/studies/study-1/interactions", () => HttpResponse.json({})),
  );
  const { rerender } = render(
    <PredictRevealBlock block={predictionBlock} onSubmitInteraction={submit} />,
  );

  expect(screen.queryByText("The lock releases.")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reveal answer" }));
  await settled();
  expect(screen.getByRole("button", { name: "Reveal answer" })).toBeDisabled();
  expect(screen.queryByText("The lock releases.")).not.toBeInTheDocument();

  rerender(
    <PredictRevealBlock
      block={predictionBlock}
      interaction={{
        event_id: "event-2",
        block_id: predictionBlock.id,
        block_revision: predictionBlock.revision,
        kind: "predict_reveal_flip",
        state: { revealed: true },
      }}
      onSubmitInteraction={submit}
    />,
  );

  expect(screen.getByText("The lock releases.")).toBeInTheDocument();
});

test("a quiz option selects, and only a second deliberate action submits it", async () => {
  let submissions = 0;
  server.use(
    http.post("/studies/study-1/interactions", () => {
      submissions += 1;
      return HttpResponse.json({});
    }),
  );
  render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);

  const check = screen.getByRole("button", { name: "Check" });
  expect(check).toBeDisabled();

  fireEvent.click(screen.getByRole("radio", { name: "Semaphore" }));
  expect(screen.getByRole("radio", { name: "Semaphore" })).toBeChecked();
  expect(submissions).toBe(0);

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  expect(submissions).toBe(0);

  fireEvent.click(check);
  await waitFor(() => expect(submissions).toBe(1));
});

test("an open quiz sends its answer to the chat with the block pinned", () => {
  const onPinBlock = vi.fn();
  render(
    <QuizBlock
      block={{ ...quizBlock, payload: { ...quizBlock.payload, quiz_type: "open" } }}
      onPinBlock={onPinBlock}
    />,
  );

  fireEvent.click(screen.getByRole("button", { name: "Answer in the chat" }));

  expect(onPinBlock).toHaveBeenCalledWith("quiz-1");
});

test("a wrong answer shows the correct answer next to the one that was picked", () => {
  render(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: false, answer: "Semaphore" })}
      onSubmitInteraction={submit}
    />,
  );

  expect(screen.getByText("Not quite")).toBeInTheDocument();
  expect(answerRow("Mutex")).toHaveTextContent("Correct answer");
  expect(answerRow("Semaphore")).toHaveTextContent("Your answer");
});

test("a verdict restored with the study renders at rest; one that lands live animates", () => {
  const answered = (
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: false, answer: "Semaphore" })}
      onSubmitInteraction={submit}
    />
  );
  const restored = render(answered);
  expect(screen.getByRole("status")).not.toHaveAttribute("data-verdict-arrival");
  restored.unmount();

  const { rerender } = render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);
  rerender(answered);
  expect(screen.getByRole("status")).toHaveAttribute("data-verdict-arrival", "live");
});

test("a live miss names the correct answer at once, without waiting on an animation", () => {
  const { rerender } = render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);
  rerender(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: false, answer: "Semaphore" })}
      onSubmitInteraction={submit}
    />,
  );

  const verdict = screen.getByRole("status");
  expect(verdict).toHaveAttribute("data-verdict-arrival", "live");
  expect(answerRow("Mutex")).toHaveTextContent("Correct answer");
  // No inline delay or opacity may hold the answer key back.
  expect(verdict.querySelector("[style]")).toBeNull();
});

test("a fill-blank miss still names the answer that was wanted", () => {
  const fillBlank = {
    ...quizBlock,
    payload: {
      question: "Which lock has one owner?",
      quiz_type: "fill_blank",
      explanation: "A mutex has one owner at a time.",
    },
  };
  render(
    <QuizBlock
      block={fillBlank}
      interaction={quizInteraction({
        correct: false,
        answer: "semaphore",
        correctAnswer: "mutex",
      })}
      onSubmitInteraction={submit}
    />,
  );

  expect(answerRow("mutex")).toHaveTextContent("Correct answer");
  expect(answerRow("semaphore")).toHaveTextContent("Your answer");
});

test("true/false marks the rows even though the recorded answer is lowercased", () => {
  const trueFalse = {
    ...quizBlock,
    payload: {
      question: "A chart expression is evaluated in the browser.",
      quiz_type: "true_false",
    },
  };
  render(
    <QuizBlock
      block={trueFalse}
      interaction={quizInteraction({
        correct: false,
        answer: "true",
        correctAnswer: "false",
      })}
      onSubmitInteraction={submit}
    />,
  );

  expect(answerRow("False")).toHaveTextContent("Correct answer");
  expect(answerRow("True")).toHaveTextContent("Your answer");
});

function answerRow(option: string): HTMLElement {
  const row = screen.getByText(option).closest("li");
  if (!(row instanceof HTMLElement)) {
    throw new Error(`no answer row for ${option}`);
  }
  return row;
}

function quizInteraction(state: {
  correct: boolean;
  answer: string;
  correctAnswer?: string;
}): InteractionProjection {
  return {
    event_id: "event-1",
    block_id: quizBlock.id,
    block_revision: quizBlock.revision,
    kind: "quiz_answer",
    state: {
      answered: true,
      answer: state.answer,
      correct: state.correct,
      revealed: true,
      correct_answer: state.correctAnswer ?? "Mutex",
    },
  };
}

test("a miss names the answer the block payload no longer carries", () => {
  expect(quizBlock.payload).not.toHaveProperty("correct_answer");

  const { unmount } = render(
    <QuizBlock block={quizBlock} onSubmitInteraction={submit} />,
  );
  expect(screen.queryByText("Correct answer")).not.toBeInTheDocument();
  unmount();

  render(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: false, answer: "Semaphore" })}
      onSubmitInteraction={submit}
    />,
  );

  expect(answerRow("Mutex")).toHaveTextContent("Correct answer");
  expect(answerRow("Semaphore")).toHaveTextContent("Your answer");
});

test("a validated plan without an accept handler does not offer Accept", () => {
  render(<PlanBlock block={planBlock} />);
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
});

test("a validated plan with an accept handler still offers Accept", () => {
  render(<PlanBlock block={planBlock} onAcceptPlan={() => Promise.resolve()} />);
  expect(screen.getByRole("button", { name: "Accept plan" })).toBeInTheDocument();
});

test("a quiz names the stake before the learner spends it", () => {
  render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);

  expect(screen.getByRole("button", { name: "Check" })).toHaveAccessibleDescription(
    "You get one attempt. The answer follows either way.",
  );
});
