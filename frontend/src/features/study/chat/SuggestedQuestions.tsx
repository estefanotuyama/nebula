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
    <div className="flex flex-col items-center gap-3 px-4 py-6">
      <p className="text-xs text-text-muted">Try asking</p>
      <div className="flex flex-col gap-2 w-full">
        {questions.map((q) => (
          <button
            key={q}
            onClick={() => onSelect(q)}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-left text-sm text-text-secondary transition-colors hover:bg-surface-hover hover:text-foreground"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
