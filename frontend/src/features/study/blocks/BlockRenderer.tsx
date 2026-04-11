import { HeadingBlock } from "./HeadingBlock"
import { TextBlock } from "./TextBlock"
import { CalloutBlock } from "./CalloutBlock"
import { KeyPointsBlock } from "./KeyPointsBlock"

type Block =
  | { type: "heading"; level: 1 | 2 | 3; text: string; source_slides: number[] }
  | { type: "text"; content: string; style: "default" | "lead"; source_slides: number[] }
  | { type: "callout"; variant: "definition" | "example" | "tip" | "warning" | "info"; title: string | null; content: string; source_slides: number[] }
  | { type: "key_points"; title: string | null; items: { text: string; icon: string | null }[]; source_slides: number[] }

interface BlockRendererProps {
  block: Block
}

const blockMap = {
  heading: HeadingBlock,
  text: TextBlock,
  callout: CalloutBlock,
  key_points: KeyPointsBlock,
}

export function BlockRenderer({ block }: BlockRendererProps) {
  const Component = blockMap[block.type as keyof typeof blockMap]
  return Component ? <Component block={block as Parameters<typeof Component>[0]["block"]} /> : null
}

export type { Block, BlockRendererProps }