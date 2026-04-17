import type { NebulaColor } from "@/features/study/lib/sectionColors"
import { HeadingBlock } from "./HeadingBlock"
import { TextBlock } from "./TextBlock"
import { CalloutBlock } from "./CalloutBlock"
import { KeyPointsBlock } from "./KeyPointsBlock"
import { ComparisonBlock } from "./ComparisonBlock"
import { TimelineBlock } from "./TimelineBlock"
import { DiagramBlock } from "./DiagramBlock"
import { CodeBlock } from "./CodeBlock"
import { FormulaBlock } from "./FormulaBlock"
import { InteractiveBlock } from "./InteractiveBlock"
import { ImageRefBlock } from "./ImageRefBlock"
import { QuizBlock } from "./QuizBlock"
import { AnalogyBlock } from "./AnalogyBlock"
import { WorkedExampleBlock } from "./WorkedExampleBlock"
import { MisconceptionBlock } from "./MisconceptionBlock"
import { PredictRevealBlock } from "./PredictRevealBlock"

type Block =
  | { type: "heading"; level: 1 | 2 | 3 | "1" | "2" | "3"; text: string; color?: string | null; source_slides: number[] }
  | { type: "text"; content: string; style: "default" | "lead"; source_slides: number[] }
  | { type: "callout"; variant: "definition" | "example" | "tip" | "warning" | "info"; title: string | null; content: string; source_slides: number[] }
  | { type: "key_points"; title: string | null; items: { text: string; icon: string | null }[]; source_slides: number[] }
  | { type: "comparison"; title: string | null; layout: "table" | "cards"; columns: { label: string; color: string | null; items: { dimension: string; value: string }[] }[]; source_slides: number[] }
  | { type: "timeline"; title: string | null; orientation: "horizontal" | "vertical"; steps: { label: string; description: string; icon: string | null }[]; source_slides: number[] }
  | { type: "diagram"; title: string | null; diagram_type: "flowchart" | "tree" | "graph" | "er" | "cycle"; nodes: { id: string; label: string; description: string | null; style: "default" | "highlight" | "muted" }[]; edges: { from: string; to: string; label: string | null; style: "solid" | "dashed" }[]; source_slides: number[] }
  | { type: "code"; language: string; code: string; title: string | null; explanation: string | null; source_slides: number[] }
  | { type: "formula"; latex: string; description: string | null; variables: { symbol: string; meaning: string }[] | null; source_slides: number[] }
  | { type: "interactive"; title: string; description: string; widget_type: "slider_chart" | "toggle_comparison" | "input_output" | "step_simulator"; config: Record<string, unknown>; source_slides: number[] }
  | { type: "image_ref"; slide_number: number; image_index: number; alt_text: string; explanation: string; source_slides: number[] }
  | { type: "quiz"; question: string; quiz_type: "multiple_choice" | "true_false" | "fill_blank"; options: string[] | null; correct_answer: string; explanation: string; source_slides: number[] }
  | { type: "analogy"; title: string; base_domain: string; target_domain: string; mappings: { base: string; target: string }[]; breaks: string; source_slides: number[] }
  | { type: "worked_example"; title: string; problem: string; subgoals: { label: string; steps: { action: string; reasoning: string }[] }[]; takeaway: string; source_slides: number[] }
  | { type: "misconception"; title: string; wrong: string; why_wrong: string; correct: string; source_slides: number[] }
  | { type: "predict_reveal"; question: string; hint: string | null; answer: string; source_slides: number[] }

interface BlockRendererProps {
  block: Block
  sectionColor?: NebulaColor
}

const blockMap = {
  heading: HeadingBlock,
  text: TextBlock,
  callout: CalloutBlock,
  key_points: KeyPointsBlock,
  comparison: ComparisonBlock,
  timeline: TimelineBlock,
  diagram: DiagramBlock,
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

export function BlockRenderer({ block, sectionColor }: BlockRendererProps) {
  const Component = blockMap[block.type as keyof typeof blockMap]
  if (!Component) return null
  return <Component block={block as Parameters<typeof Component>[0]["block"]} sectionColor={sectionColor as never} />
}

export type { Block, BlockRendererProps }