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

type Block =
  | { type: "heading"; level: 1 | 2 | 3; text: string; source_slides: number[] }
  | { type: "text"; content: string; style: "default" | "lead"; source_slides: number[] }
  | { type: "callout"; variant: "definition" | "example" | "tip" | "warning" | "info"; title: string | null; content: string; source_slides: number[] }
  | { type: "key_points"; title: string | null; items: { text: string; icon: string | null }[]; source_slides: number[] }
  | { type: "comparison"; title: string | null; layout: "table" | "cards"; columns: { label: string; color: string | null; items: { dimension: string; value: string }[] }[]; source_slides: number[] }
  | { type: "timeline"; title: string | null; orientation: "horizontal" | "vertical"; steps: { label: string; description: string; icon: string | null }[]; source_slides: number[] }
  | { type: "diagram"; title: string | null; diagram_type: "flowchart" | "hierarchy" | "cycle"; nodes: { id: string; label: string; description: string | null; style: "default" | "highlight" | "muted" }[]; edges: { from: string; to: string; label: string | null; style: "solid" | "dashed" }[]; source_slides: number[] }
  | { type: "code"; language: string; code: string; title: string | null; explanation: string | null; source_slides: number[] }
  | { type: "formula"; latex: string; description: string | null; variables: { symbol: string; meaning: string }[] | null; source_slides: number[] }
  | { type: "interactive"; title: string; description: string; widget_type: "slider_chart"; config: { parameters: { name: string; variable: string; min: number; max: number; step: number; default: number }[]; outputs: { label: string; expression: string; chart_type: string | null }[] }; source_slides: number[] }

interface BlockRendererProps {
  block: Block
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
}

export function BlockRenderer({ block }: BlockRendererProps) {
  const Component = blockMap[block.type as keyof typeof blockMap]
  return Component ? <Component block={block as Parameters<typeof Component>[0]["block"]} /> : null
}

export type { Block, BlockRendererProps }