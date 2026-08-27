import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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

const openQuizBlock = {
  ...quizBlock,
  id: "quiz-open",
  payload: {
    question: "Why does a mutex have one owner?",
    quiz_type: "open",
    explanation: "Ownership is what makes release meaningful.",
  },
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

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));

  expect(screen.getByText("Submitting answer…")).toHaveAttribute("aria-busy", "true");
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();
  await waitFor(() => expect(resolveResponse).toBeDefined());
  resolveResponse?.();
  await waitFor(() => expect(screen.queryByText("Submitting answer…")).not.toBeInTheDocument());
  expect(screen.queryByText("Correct")).not.toBeInTheDocument();

  rerender(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: true, answer: "Mutex" })}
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

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));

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

test("a quiz option selects, and only a second deliberate action submits it", async () => {
  // The server records one interaction per block revision permanently and a wrong answer cancels
  // any in-flight run, so the first click may not be the one that spends the attempt.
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

  // Changing your mind before committing costs nothing.
  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  expect(submissions).toBe(0);

  fireEvent.click(check);
  await waitFor(() => expect(submissions).toBe(1));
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
  // Options render as "True"/"False" while the block stores "true"/"false" and the submit path
  // lowercases, so the marker comparison cannot be an equality check.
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

test("right and wrong are told apart by more than one word", () => {
  // --correct / --correct-soft and @keyframes correct-pulse were built for exactly this and were
  // referenced nowhere; both outcomes rendered in the same bg-bg-elev box at the same size.
  const { unmount } = render(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: true, answer: "Mutex" })}
      onSubmitInteraction={submit}
    />,
  );
  const right = screen.getByRole("status");
  expect(right).toHaveTextContent("Correct");
  expect(right).toHaveClass("bg-correct-soft", "motion-safe:animate-correct-pulse");
  unmount();

  render(
    <QuizBlock
      block={quizBlock}
      interaction={quizInteraction({ correct: false, answer: "Semaphore" })}
      onSubmitInteraction={submit}
    />,
  );
  const wrong = screen.getByRole("status");
  expect(wrong).toHaveTextContent("Not quite");
  expect(wrong).toHaveClass("bg-warning-soft");
  expect(wrong).not.toHaveClass("bg-correct-soft");
});

test("an unselected option's dot is a mark, so it is painted from the fg ramp", () => {
  // The dot is the only thing that says which option is selected, which WCAG 1.4.11 holds to 3:1.
  // On --surface the edge ramp's top step measured 1.57:1 against the 16.7:1 of the selected state.
  render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);

  const dot = optionDot("Mutex");

  expect(dot).toHaveClass("border-fg-faint");
  expect(dot.className).not.toMatch(/border-edge/);
});

function optionDot(option: string): HTMLElement {
  const dot = screen.getByRole("radio", { name: option }).parentElement?.querySelector("span");
  if (!(dot instanceof HTMLElement)) {
    throw new Error(`no selection dot for ${option}`);
  }
  return dot;
}

function answerRow(option: string): HTMLElement {
  const row = screen.getByText(option).closest("li");
  if (!(row instanceof HTMLElement)) {
    throw new Error(`no answer row for ${option}`);
  }
  return row;
}

// The answer key never reaches the client inside a block payload, so the projection the server
// writes when it grades the attempt is what carries it (backend runs/interactions.py).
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
  // The payload served to the browser has no correct_answer: the server grades and records one
  // permanent attempt per block revision, so a key readable in devtools voids the record. Stripping
  // it must not cost the corrective feedback, which is the least contested retrieval-practice
  // finding, so the graded projection carries the answer back after the attempt.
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

// jsdom has no hover, so the assertion is the declaration: both call sites carried a byte-identical
// class string with no `hover:` and no `active:` at all. This is the highest-emphasis control the
// canvas owns, and the secondary Check button beside it is specified down to disabled:hover:bg-transparent.
test.each([
  ["Reveal answer", <PredictRevealBlock block={predictionBlock} onSubmitInteraction={submit} />],
  ["Accept plan", <PlanBlock block={planBlock} onAcceptPlan={() => Promise.resolve()} />],
])("the %s button answers the mouse", (name, element) => {
  render(element);
  const button = screen.getByRole("button", { name });

  expect(button.className).toMatch(/\bhover:/);
  expect(button.className).toMatch(/\bactive:/);
});

test("a validated plan without an accept handler does not offer Accept", () => {
  render(<PlanBlock block={planBlock} />);
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
});

test("a validated plan with an accept handler still offers Accept", () => {
  render(<PlanBlock block={planBlock} onAcceptPlan={() => Promise.resolve()} />);
  expect(screen.getByRole("button", { name: "Accept plan" })).toBeInTheDocument();
});

// --nebula-accent and --fg are the same value after the monochrome collapse, so `text-brand
// hover:text-fg` was a literal no-op -- on the only affordance an open-response quiz has.
test("an open question offers a control, not a colour that never changes", () => {
  render(<QuizBlock block={openQuizBlock} onPinBlock={() => undefined} />);
  const action = screen.getByRole("button", { name: "Answer in the chat" });

  expect(action.className).not.toMatch(/text-brand/);
  expect(action.className).toMatch(/border-edge/);
});

// WCAG 1.4.11 holds the visual information *required* to identify a control to 3:1. Every other
// bordered control in the app carries a label or an icon from the fg ramp at 15-18:1, so its hairline
// is a boundary and stays on the edge ramp; this field carries nothing at all -- no placeholder, an
// sr-only label -- so the box is the control, and border-edge measured 1.28:1 against its surface.
test("the one field that is blank at rest draws its own boundary", () => {
  render(
    <QuizBlock
      block={{ ...quizBlock, payload: { ...quizBlock.payload, quiz_type: "fill_blank" } }}
      onSubmitInteraction={submit}
    />,
  );

  const field = screen.getByLabelText("Your answer");
  expect(field.className).toContain("border-fg-faint");
  expect(field.className).not.toMatch(/\bborder-edge\b/);
});

test("a quiz names the stake before the learner spends it", () => {
  // A second POST to the same block revision comes back 409 interaction_already_recorded, and
  // "Check" is the affordance of a resubmittable form, so the one-shot rule has to be readable at
  // the control that spends the attempt rather than only after it is gone.
  render(<QuizBlock block={quizBlock} onSubmitInteraction={submit} />);

  expect(screen.getByRole("button", { name: "Check" })).toHaveAccessibleDescription(
    "You get one attempt. The answer follows either way.",
  );
});
