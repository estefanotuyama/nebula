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

// v2:
//  \u2022 \u201CCheck yourself\u201D eyebrow + index signposts the block.
//  \u2022 Question rendered in the editorial serif (slightly larger) so it reads
//    like a textbook prompt rather than a UI label.
//  \u2022 Lavender-tinted container instead of the old loud left-border.
//  \u2022 Options use mono letter chips (A / B / C) that swap to a check on
//    correct answers \u2014 less generic than \u201Cradio look\u201D buttons.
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
  const accentText = colorClasses?.text ?? "text-nebula-violet"

  return (
    <div ref={ref} className="group my-6">
      <div className="rounded-2xl border border-nebula-violet/20 bg-gradient-to-b from-nebula-violet-bg to-transparent p-6">
        {/* eyebrow */}
        <div className="mb-3 flex items-center gap-2">
          <span className={`text-[10px] font-bold uppercase tracking-[0.18em] ${accentText}`}>
            Check yourself
          </span>
          <span className="h-px flex-1 bg-nebula-violet/20" />
        </div>

        <p className="mb-5 font-editorial text-[19px] font-medium leading-[1.4] text-foreground">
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

              let containerClasses =
                "flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-colors"
              let chipClasses =
                "flex h-[22px] w-[22px] flex-shrink-0 items-center justify-center rounded-md font-mono text-[11px] font-semibold"

              if (showResult) {
                if (isCorrect) {
                  containerClasses += " border-nebula-emerald/45 bg-nebula-emerald-bg text-nebula-emerald"
                  chipClasses += " bg-nebula-emerald text-background"
                } else {
                  containerClasses += " border-nebula-rose/45 bg-nebula-rose-bg text-nebula-rose"
                  chipClasses += " bg-nebula-rose text-background"
                }
              } else if (checked && isCorrectOption) {
                containerClasses += " border-nebula-emerald/45 bg-nebula-emerald-bg text-nebula-emerald"
                chipClasses += " bg-nebula-emerald text-background"
              } else if (isSelected) {
                containerClasses += " border-nebula-violet/45 bg-surface text-foreground"
                chipClasses += " bg-nebula-violet text-background"
              } else {
                containerClasses += " border-border-subtle bg-surface text-text-secondary hover:border-nebula-violet/30 hover:text-foreground"
                chipClasses += " bg-surface-subtle text-text-muted"
              }

              const showCheck =
                (showResult && isCorrect) || (checked && isCorrectOption)

              return (
                <motion.button
                  key={option}
                  type="button"
                  onClick={() => !checked && setSelected(option)}
                  disabled={checked}
                  className={`${containerClasses}${checked && isCorrectOption && isCorrect ? " animate-correct-pulse" : ""}`}
                  variants={staggerItemVariants}
                >
                  <span className={chipClasses}>
                    {showCheck ? (
                      <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M20 6 9 17l-5-5" />
                      </svg>
                    ) : (
                      letter
                    )}
                  </span>
                  <span className="flex-1">{option}</span>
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
            className="w-full rounded-xl border border-border-subtle bg-surface px-4 py-2.5 text-sm text-foreground placeholder:text-text-muted focus:border-nebula-violet/45 focus:outline-none disabled:opacity-60"
          />
        )}

        <div className="mt-4 flex items-center gap-3">
          {!checked ? (
            <button
              type="button"
              onClick={handleCheck}
              disabled={!userAnswer}
              className="rounded-lg bg-nebula-violet px-4 py-2 text-sm font-medium text-background transition-colors hover:brightness-110 disabled:opacity-40"
            >
              Check
            </button>
          ) : (
            <button
              type="button"
              onClick={handleReset}
              className="rounded-lg bg-surface px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-surface-hover"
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
              {isCorrect ? "Right \u2014 nice." : "Not quite."}
            </motion.span>
          )}
        </div>

        {checked && (
          <motion.div
            className="mt-4 rounded-xl border border-border-subtle bg-surface px-4 py-3"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: "easeOut" }}
          >
            <p className="text-[13.5px] leading-relaxed text-text-secondary">
              <span className={`mr-1.5 font-semibold ${isCorrect ? "text-nebula-emerald" : "text-nebula-rose"}`}>
                {isCorrect ? "Why \u2014" : "Because \u2014"}
              </span>
              {block.explanation}
            </p>
          </motion.div>
        )}
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
