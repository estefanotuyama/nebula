import { useState } from "react"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { SourceBadge } from "./SourceBadge"

interface QuizBlockProps {
  block: {
    type: "quiz"
    question: string
    quiz_type: "multiple_choice" | "true_false" | "fill_blank"
    options: string[] | null
    correct_answer: string
    explanation: string
    source_slides: number[]
  }
  sectionColor?: NebulaColor
}

export function QuizBlock({ block, sectionColor }: QuizBlockProps) {
  const [selected, setSelected] = useState<string | null>(null)
  const [input, setInput] = useState("")
  const [checked, setChecked] = useState(false)

  const userAnswer = block.quiz_type === "fill_blank" ? input.trim() : selected
  const isCorrect =
    userAnswer?.toLowerCase() === block.correct_answer.toLowerCase()

  function handleCheck() {
    if (userAnswer) setChecked(true)
  }

  function handleReset() {
    setSelected(null)
    setInput("")
    setChecked(false)
  }

  const options =
    block.quiz_type === "true_false"
      ? ["True", "False"]
      : block.options ?? []

  const colorClasses = sectionColor ? sectionColorMap[sectionColor] : null

  return (
    <div className="group my-4">
      <div className={`rounded-[10px] ${colorClasses ? `border-l-2 ${colorClasses.borderLeft} ${colorClasses.bg}` : "border border-border bg-surface"} p-[22px]`}>
        <p className="mb-4 text-sm font-semibold text-foreground">
          {block.question}
        </p>

        {block.quiz_type !== "fill_blank" && (
          <div className="flex flex-col gap-2">
            {options.map((option) => {
              const isSelected = selected === option
              const showResult = checked && isSelected
              const isCorrectOption =
                option.toLowerCase() === block.correct_answer.toLowerCase()

              let optionClasses =
                "w-full rounded-lg border px-4 py-2.5 text-left text-sm transition-colors"

              if (showResult) {
                optionClasses += isCorrect
                  ? " border-nebula-green bg-nebula-green-bg text-nebula-green"
                  : " border-nebula-red bg-nebula-red-bg text-nebula-red"
              } else if (checked && isCorrectOption) {
                optionClasses +=
                  " border-nebula-green bg-nebula-green-bg text-nebula-green"
              } else if (isSelected) {
                optionClasses +=
                  " border-text-muted bg-surface-subtle text-foreground"
              } else {
                optionClasses +=
                  " border-border bg-transparent text-text-secondary hover:border-text-muted hover:text-foreground"
              }

              return (
                <button
                  key={option}
                  type="button"
                  onClick={() => !checked && setSelected(option)}
                  disabled={checked}
                  className={optionClasses}
                >
                  {option}
                </button>
              )
            })}
          </div>
        )}

        {block.quiz_type === "fill_blank" && (
          <input
            type="text"
            value={input}
            onChange={(e) => !checked && setInput(e.target.value)}
            disabled={checked}
            placeholder="Type your answer..."
            className="w-full rounded-lg border border-border bg-transparent px-4 py-2.5 text-sm text-foreground placeholder:text-text-muted focus:border-text-muted focus:outline-none disabled:opacity-60"
          />
        )}

        <div className="mt-4 flex items-center gap-3">
          {!checked ? (
            <button
              type="button"
              onClick={handleCheck}
              disabled={!userAnswer}
              className="rounded-lg bg-surface-subtle px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-border disabled:opacity-40"
            >
              Check
            </button>
          ) : (
            <button
              type="button"
              onClick={handleReset}
              className="rounded-lg bg-surface-subtle px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-border"
            >
              Try again
            </button>
          )}

          {checked && (
            <span
              className={`text-sm font-medium ${isCorrect ? "text-nebula-green" : "text-nebula-red"}`}
            >
              {isCorrect ? "Correct!" : "Incorrect"}
            </span>
          )}
        </div>

        {checked && (
          <div className="mt-4 rounded-lg border border-border bg-surface-subtle px-4 py-3">
            <p className="text-[13px] leading-relaxed text-text-secondary">
              {block.explanation}
            </p>
          </div>
        )}
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
