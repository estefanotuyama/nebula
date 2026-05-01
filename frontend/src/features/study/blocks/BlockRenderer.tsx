import { lazy, Suspense, type ComponentType } from "react"
import { MessageCircle } from "lucide-react"
import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { HeadingBlock } from "./HeadingBlock"
import { TextBlock } from "./TextBlock"
import { CalloutBlock } from "./CalloutBlock"
import { KeyPointsBlock } from "./KeyPointsBlock"
import { ComparisonBlock } from "./ComparisonBlock"
import { TimelineBlock } from "./TimelineBlock"
import { CodeBlock } from "./CodeBlock"
import { FormulaBlock } from "./FormulaBlock"
import { InteractiveBlock } from "./InteractiveBlock"
import { ImageRefBlock } from "./ImageRefBlock"
import { QuizBlock } from "./QuizBlock"
import { AnalogyBlock } from "./AnalogyBlock"
import { WorkedExampleBlock } from "./WorkedExampleBlock"
import { MisconceptionBlock } from "./MisconceptionBlock"
import { PredictRevealBlock } from "./PredictRevealBlock"

const LazyDiagramBlock = lazy(() =>
  import("./DiagramBlock").then((m) => ({ default: m.DiagramBlock }))
)

function DiagramBlockWrapper(props: Parameters<typeof LazyDiagramBlock>[0]) {
  return (
    <Suspense fallback={<div className="h-[400px] animate-pulse rounded-lg bg-surface" />}>
      <LazyDiagramBlock {...props} />
    </Suspense>
  )
}

type Block =
  | { type: "heading"; id?: string; level: 1 | 2 | 3 | "1" | "2" | "3"; text: string; color?: string | null; source_slides: number[] }
  | { type: "text"; id?: string; content: string; style: "default" | "lead"; source_slides: number[] }
  | { type: "callout"; id?: string; variant: "definition" | "example" | "tip" | "warning" | "info"; title: string | null; content: string; source_slides: number[] }
  | { type: "key_points"; id?: string; title: string | null; items: { text: string; icon: string | null }[]; source_slides: number[] }
  | { type: "comparison"; id?: string; title: string | null; layout: "table" | "cards"; columns: { label: string; color: string | null; items: { dimension: string; value: string }[] }[]; source_slides: number[] }
  | { type: "timeline"; id?: string; title: string | null; orientation: "horizontal" | "vertical"; steps: { label: string; description: string; icon: string | null }[]; source_slides: number[] }
  | { type: "diagram"; id?: string; title: string | null; diagram_type: "flowchart" | "tree" | "graph" | "er" | "cycle"; nodes: { id: string; label: string; description: string | null; style: "default" | "highlight" | "muted" }[]; edges: { from: string; to: string; label: string | null; style: "solid" | "dashed" }[]; source_slides: number[] }
  | { type: "code"; id?: string; language: string; code: string; title: string | null; explanation: string | null; source_slides: number[] }
  | { type: "formula"; id?: string; latex: string; description: string | null; variables: { symbol: string; meaning: string }[] | null; source_slides: number[] }
  | { type: "interactive"; id?: string; title: string; description: string; widget_type: "slider_chart" | "toggle_comparison" | "input_output" | "step_simulator"; config: Record<string, unknown>; source_slides: number[] }
  | { type: "image_ref"; id?: string; slide_number: number; image_index: number; alt_text: string; explanation: string; image_url?: string; source_slides: number[] }
  | { type: "quiz"; id?: string; question: string; quiz_type: "multiple_choice" | "true_false" | "fill_blank"; options: string[] | null; correct_answer: string; explanation: string; source_slides: number[] }
  | { type: "analogy"; id?: string; title: string; base_domain: string; target_domain: string; mappings: { base: string; target: string }[]; breaks: string; source_slides: number[] }
  | { type: "worked_example"; id?: string; title: string; problem: string; subgoals: { label: string; steps: { action: string; reasoning: string }[] }[]; takeaway: string; source_slides: number[] }
  | { type: "misconception"; id?: string; title: string; wrong: string; why_wrong: string; correct: string; source_slides: number[] }
  | { type: "predict_reveal"; id?: string; question: string; hint: string | null; answer: string; source_slides: number[] }

interface BlockRendererProps {
  block: Block
  // Index of this block in the study — used to derive a stable section id
  // (heading-only) so the TOC rail can scroll-jump and observe in-view.
  blockIndex?: number
  sectionColor?: NebulaColor
  onChatBlock?: (block: Block) => void
}

const blockMap = {
  heading: HeadingBlock,
  text: TextBlock,
  callout: CalloutBlock,
  key_points: KeyPointsBlock,
  comparison: ComparisonBlock,
  timeline: TimelineBlock,
  diagram: DiagramBlockWrapper,
  code: CodeBlock,
  formula: FormulaBlock,
  interactive: InteractiveBlock,
  image_ref: ImageRefBlock,
  quiz: QuizBlock,
  analogy: AnalogyBlock,
  worked_example: WorkedExampleBlock,
  misconception: MisconceptionBlock,
  predict_reveal: PredictRevealBlock,
}

const chatExcludedTypes = new Set(["heading"])

export function BlockRenderer({ block, blockIndex, sectionColor, onChatBlock }: BlockRendererProps) {
  const Component = blockMap[block.type as keyof typeof blockMap] as
    | ComponentType<{ block: Block; sectionColor?: NebulaColor }>
    | undefined
  if (!Component) return null

  const showChatAction = onChatBlock && !chatExcludedTypes.has(block.type)

  // Tag heading blocks with a stable DOM id so the TOC rail can jump/track.
  // We mirror the same id derivation in deriveToc().
  const sectionId =
    block.type === "heading"
      ? (block.id ?? (blockIndex !== undefined ? `section-${blockIndex}` : undefined))
      : undefined

  return (
    <div id={sectionId} className="group/chat relative scroll-mt-12">
      <Component block={block} sectionColor={sectionColor} />
      {showChatAction && (
        <button
          onClick={() => onChatBlock(block)}
          className="absolute -right-10 top-1 flex size-7 items-center justify-center rounded-md text-text-muted opacity-0 transition-all hover:bg-surface-hover hover:text-foreground group-hover/chat:opacity-100"
          title="Ask AI about this"
        >
          <MessageCircle className="size-3.5" />
        </button>
      )}
    </div>
  )
}

export type { Block, BlockRendererProps }
