import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { InteractionProjection, SubmitInteractionCommand } from "../types";
import { submitStudyInteraction } from "@/lib/api";
import { server } from "@/test/server";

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
    correct_answer: "Mutex",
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

function submit(command: SubmitInteractionCommand): Promise<void> {
  return submitStudyInteraction("study-1", command).then(() => undefined);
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

  fireEvent.click(screen.getByRole("button", { name: "Mutex" }));

  expect(screen.getByText("Submitting answer…")).toHaveAttribute("aria-busy", "true");
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();
  await waitFor(() => expect(resolveResponse).toBeDefined());
  resolveResponse?.();
  await waitFor(() => expect(screen.queryByText("Submitting answer…")).not.toBeInTheDocument());
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();

  rerender(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: true })}
      onSubmitInteraction={submit}
    />,
  );

  expect(screen.getByText("Correct")).toBeInTheDocument();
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

  fireEvent.click(screen.getByRole("button", { name: "Mutex" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("could not be submitted");
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();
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
  await waitFor(() => expect(screen.queryByText("Revealing answer…")).not.toBeInTheDocument());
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

function quizInteraction(state: { correct: boolean }): InteractionProjection {
  return {
    event_id: "event-1",
    block_id: quizBlock.id,
    block_revision: quizBlock.revision,
    kind: "quiz_answer",
    state: { answered: true, answer: "Mutex", correct: state.correct, revealed: true },
  };
}
