import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { QuizBlock } from "./QuizBlock"

const multipleChoiceBlock = {
  type: "quiz" as const,
  question: "What is 2 + 2?",
  quiz_type: "multiple_choice" as const,
  options: ["3", "4", "5"],
  correct_answer: "4",
  explanation: "Basic addition.",
  source_slides: [1],
}

const trueFalseBlock = {
  type: "quiz" as const,
  question: "The sky is blue.",
  quiz_type: "true_false" as const,
  options: null,
  correct_answer: "True",
  explanation: "Due to light scattering.",
  source_slides: [2],
}

const fillBlankBlock = {
  type: "quiz" as const,
  question: "The capital of France is ___.",
  quiz_type: "fill_blank" as const,
  options: null,
  correct_answer: "Paris",
  explanation: "Paris is the capital of France.",
  source_slides: [3],
}

describe("QuizBlock", () => {
  it("renders question text", () => {
    render(<QuizBlock block={multipleChoiceBlock} />)

    expect(screen.getByText("What is 2 + 2?")).toBeInTheDocument()
  })

  it("renders multiple choice options", () => {
    render(<QuizBlock block={multipleChoiceBlock} />)

    expect(screen.getByRole("button", { name: /3/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /4/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /5/ })).toBeInTheDocument()
  })

  it("shows correct feedback on right answer", async () => {
    const user = userEvent.setup()
    render(<QuizBlock block={multipleChoiceBlock} />)

    await user.click(screen.getByRole("button", { name: /4/ }))
    await user.click(screen.getByRole("button", { name: "Check" }))

    expect(screen.getByText("Right — nice.")).toBeInTheDocument()
    expect(screen.getByText(/Basic addition/)).toBeInTheDocument()
  })

  it("shows incorrect feedback on wrong answer", async () => {
    const user = userEvent.setup()
    render(<QuizBlock block={multipleChoiceBlock} />)

    await user.click(screen.getByRole("button", { name: /3/ }))
    await user.click(screen.getByRole("button", { name: "Check" }))

    expect(screen.getByText("Not quite.")).toBeInTheDocument()
    expect(screen.getByText(/Basic addition/)).toBeInTheDocument()
  })

  it("renders true/false buttons", () => {
    render(<QuizBlock block={trueFalseBlock} />)

    expect(screen.getByRole("button", { name: /True/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /False/ })).toBeInTheDocument()
  })

  it("handles true/false correct answer", async () => {
    const user = userEvent.setup()
    render(<QuizBlock block={trueFalseBlock} />)

    await user.click(screen.getByRole("button", { name: /True/ }))
    await user.click(screen.getByRole("button", { name: "Check" }))

    expect(screen.getByText("Right — nice.")).toBeInTheDocument()
    expect(screen.getByText(/Due to light scattering/)).toBeInTheDocument()
  })

  it("renders fill in the blank input", () => {
    render(<QuizBlock block={fillBlankBlock} />)

    expect(screen.getByPlaceholderText("Type your answer...")).toBeInTheDocument()
  })

  it("handles fill in the blank correct answer", async () => {
    const user = userEvent.setup()
    render(<QuizBlock block={fillBlankBlock} />)

    await user.type(screen.getByPlaceholderText("Type your answer..."), "Paris")
    await user.click(screen.getByRole("button", { name: "Check" }))

    expect(screen.getByText("Right — nice.")).toBeInTheDocument()
    expect(screen.getByText(/Paris is the capital of France/)).toBeInTheDocument()
  })

  it("allows retry after checking", async () => {
    const user = userEvent.setup()
    render(<QuizBlock block={multipleChoiceBlock} />)

    await user.click(screen.getByRole("button", { name: /3/ }))
    await user.click(screen.getByRole("button", { name: "Check" }))

    expect(screen.getByText("Not quite.")).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Try again" }))

    expect(screen.queryByText("Not quite.")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Check" })).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(<QuizBlock block={multipleChoiceBlock} />)

    expect(screen.getByText("s.1")).toBeInTheDocument()
  })
})
