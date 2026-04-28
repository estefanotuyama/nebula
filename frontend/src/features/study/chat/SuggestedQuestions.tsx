import { Eyebrow } from "@/components/atmosphere"

interface SuggestedQuestionsProps {
  blockType?: string | null
  onSelect: (question: string) => void
}

function getQuestions(blockType?: string | null): string[] {
  switch (blockType) {
    case "text":
    case "callout":
      return [
        "Explain this in simpler terms",
        "Why is this important?",
        "Give me a real-world example",
      ]
    case "formula":
      return [
        "Break down this formula step by step",
        "When would I use this?",
        "Can you show an example with numbers?",
      ]
    case "code":
      return [
        "Walk me through this code",
        "What would happen if I changed it?",
        "Can you explain the key parts?",
      ]
    case "diagram":
      return [
        "Explain this diagram step by step",
        "Why are these connected?",
        "What's the most important part?",
      ]
    case "quiz":
      return [
        "Explain why the correct answer is right",
        "Why are the other options wrong?",
        "Can you give me a similar question?",
      ]
    case "comparison":
      return [
        "What's the key difference here?",
        "When should I use one over the other?",
        "Can you explain with an example?",
      ]
    default:
      return [
        "Summarize the key concepts",
        "What should I focus on?",
        "Explain the most important idea here",
      ]
  }
}

export function SuggestedQuestions({
  blockType,
  onSelect,
}: SuggestedQuestionsProps) {
  const questions = getQuestions(blockType)

  return (
    <div className="flex flex-col gap-3">
      <Eyebrow>Try asking</Eyebrow>
      <div className="flex flex-col">
        {questions.map((q, i) => (
          <button
            key={q}
            onClick={() => onSelect(q)}
            className="serif py-2.5 text-left text-fg-secondary italic transition-colors hover:text-fg"
            style={{
              fontSize: 13.5,
              lineHeight: 1.5,
              borderTop:
                i === 0
                  ? undefined
                  : "1px solid rgba(244, 245, 251, 0.06)",
            }}
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
