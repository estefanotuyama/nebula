import { useState } from "react"
import { motion } from "framer-motion"
import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerItemVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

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
}

export function QuizBlock({ block }: QuizBlockProps) {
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

  return (
    <div ref={ref} className="group my-6">
      <StudyAccentCard accent={getBlockAccent("quiz")} padding="22px 24px">
        <Eyebrow className="study-accent-label">Check yourself</Eyebrow>

        <p
          className="serif mt-3 mb-5 text-fg"
          style={{ fontSize: 19, lineHeight: 1.4, fontWeight: 500 }}
        >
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
            {options.map((option, idx) => {
              const isSelected = selected === option
              const showResult = checked && isSelected
              const isCorrectOption =
                option.toLowerCase() === block.correct_answer.toLowerCase()
              const letter = String.fromCharCode(65 + idx)

              const showCorrectGlow =
                (showResult && isCorrect) || (checked && isCorrectOption)
              const showWrongGlow = showResult && !isCorrect

              const baseStyle: React.CSSProperties = {
                borderRadius: 12,
                padding: "10px 14px",
                background: "var(--bg-elev)",
                boxShadow: showCorrectGlow
                  ? "inset 0 0 0 1px var(--correct), 0 0 30px -8px var(--correct-soft)"
                  : showWrongGlow
                    ? "inset 0 0 0 1px var(--warning), 0 0 30px -8px var(--warning-soft)"
                    : isSelected
                      ? "inset 0 0 0 1px var(--nebula-accent-glow)"
                      : "inset 0 0 0 1px var(--edge-faint)",
              }

              const chipStyle: React.CSSProperties = {
                width: 22,
                height: 22,
                borderRadius: 6,
                fontSize: 11,
                fontWeight: 600,
                background: showCorrectGlow
                  ? "var(--correct)"
                  : showWrongGlow
                    ? "var(--warning)"
                    : "var(--surface-2)",
                color: showCorrectGlow || showWrongGlow ? "var(--bg)" : undefined,
              }

              const showCheck = showCorrectGlow

              return (
                <motion.button
                  key={option}
                  type="button"
                  onClick={() => !checked && setSelected(option)}
                  disabled={checked}
                  className="flex w-full items-center gap-3 text-left text-fg-secondary transition-all hover:text-fg disabled:cursor-default"
                  style={baseStyle}
                  variants={staggerItemVariants}
                >
                  <span
                    className="mono flex flex-shrink-0 items-center justify-center text-fg-faint"
                    style={chipStyle}
                  >
                    {showCheck ? (
                      <svg
                        viewBox="0 0 24 24"
                        className="h-3 w-3"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      >
                        <path d="M20 6 9 17l-5-5" />
                      </svg>
                    ) : (
                      letter
                    )}
                  </span>
                  <span className="flex-1" style={{ fontSize: 13.5 }}>
                    {option}
                  </span>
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
            className="w-full rounded-md px-4 py-2.5 text-fg placeholder:text-fg-muted focus:outline-none disabled:opacity-60"
            style={{
              fontSize: 14,
              background: "var(--bg-elev)",
              boxShadow: "inset 0 0 0 1px var(--edge)",
            }}
          />
        )}

        <div className="mt-5 flex items-center gap-3">
          {!checked ? (
            <button
              type="button"
              onClick={handleCheck}
              disabled={!userAnswer}
              className="rounded-full px-4 py-1.5 text-fg transition-colors hover:bg-fg/10 disabled:opacity-40"
              style={{
                fontSize: 13,
                boxShadow: "inset 0 0 0 1px var(--edge-strong)",
              }}
            >
              Check
            </button>
          ) : (
            <button
              type="button"
              onClick={handleReset}
              className="rounded-full px-4 py-1.5 text-fg-secondary transition-colors hover:text-fg"
              style={{
                fontSize: 13,
                boxShadow: "inset 0 0 0 1px var(--edge)",
              }}
            >
              Try again
            </button>
          )}

          {checked && (
            <motion.span
              className="serif italic"
              style={{
                fontSize: 14,
                color: isCorrect ? "var(--correct)" : "var(--warning)",
              }}
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.3, ease: [0.34, 1.56, 0.64, 1] }}
            >
              {isCorrect ? "Right — nice." : "Not quite."}
            </motion.span>
          )}
        </div>

        {checked && (
          <motion.div
            className="mt-4 rounded-md px-4 py-3"
            style={{
              background: "var(--bg-elev)",
              boxShadow: "inset 0 0 0 1px var(--edge-faint)",
            }}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: "easeOut" }}
          >
            <p
              className="text-fg-secondary"
              style={{ fontSize: 13.5, lineHeight: 1.6 }}
            >
              <span
                className="mr-1.5"
                style={{
                  fontWeight: 550,
                  color: isCorrect ? "var(--correct)" : "var(--warning)",
                }}
              >
                {isCorrect ? "Why —" : "Because —"}
              </span>
              {block.explanation}
            </p>
          </motion.div>
        )}
      </StudyAccentCard>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
