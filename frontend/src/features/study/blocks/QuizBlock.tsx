import { useState } from "react"
import { motion } from "framer-motion"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { sectionColorMap } from "@/features/study/lib/sectionColors"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerItemVariants } from "@/features/study/lib/animationVariants"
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
  const { ref, isInView } = useBlockInView()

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
    <div ref={ref} className="group my-4">
      <div className={`rounded-[10px] ${colorClasses ? `border-l-2 ${colorClasses.borderLeft} ${colorClasses.bg}` : "border border-border bg-surface"} p-[22px]`}>
        <p className="mb-4 text-sm font-semibold text-foreground">
          {block.question}
        </p>

        {block.quiz_type !== "fill_blank" && (
          <motion.div
            className="flex flex-col gap-2"
            initial="hidden"
            animate={isInView ? "visible" : "hidden"}
            variants={{
              hidden: { opacity: 0 },
              visible: {
                opacity: 1,
                transition: { staggerChildren: 0.08, duration: 0.2 },
              },
            }}
          >
            {options.map((option) => {
              const isSelected = selected === option
              const showResult = checked && isSelected
              const isCorrectOption =
                option.toLowerCase() === block.correct_answer.toLowerCase()

              let optionClasses =
                "w-full rounded-lg border px-4 py-2.5 text-left text-sm transition-colors"

              if (showResult) {
                optionClasses += isCorrect
                  ? " border-nebula-emerald bg-nebula-emerald-bg text-nebula-emerald"
                  : " border-nebula-rose bg-nebula-rose-bg text-nebula-rose"
              } else if (checked && isCorrectOption) {
                optionClasses +=
                  " border-nebula-emerald bg-nebula-emerald-bg text-nebula-emerald"
              } else if (isSelected) {
                optionClasses +=
                  " border-text-muted bg-surface-subtle text-foreground"
              } else {
                optionClasses +=
                  " border-border bg-transparent text-text-secondary hover:border-text-muted hover:text-foreground"
              }

              return (
                <motion.button
                  key={option}
                  type="button"
                  onClick={() => !checked && setSelected(option)}
                  disabled={checked}
                  className={`${optionClasses}${checked && isCorrectOption && isCorrect ? " animate-correct-pulse" : ""}`}
                  variants={staggerItemVariants}
                >
                  {option}
                </motion.button>
              )
            })}
          </motion.div>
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
            <motion.span
              className={`text-sm font-medium ${isCorrect ? "text-nebula-emerald" : "text-nebula-rose"}`}
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.3, ease: [0.34, 1.56, 0.64, 1] }}
            >
              {isCorrect ? "Correct!" : "Incorrect"}
            </motion.span>
          )}
        </div>

        {checked && (
          <motion.div
            className="mt-4 rounded-lg border border-border bg-surface-subtle px-4 py-3"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: "easeOut" }}
          >
            <p className="text-[13px] leading-relaxed text-text-secondary">
              {block.explanation}
            </p>
          </motion.div>
        )}
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
