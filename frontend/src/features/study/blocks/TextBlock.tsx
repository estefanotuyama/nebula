import { InlineMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

type TextBlockProps = {
  block: CanvasBlock;
};

export function TextBlock({ block }: TextBlockProps) {
  const content = readString(block.payload, "content");
  const isLead = block.payload.style === "lead";

  return (
    <InlineMarkdown
      className={
        isLead
          ? "max-w-[75ch] text-lg leading-relaxed text-fg-secondary"
          : "max-w-[75ch] leading-relaxed text-fg-secondary"
      }
    >
      {content}
    </InlineMarkdown>
  );
}

function readString(payload: Record<string, unknown>, key: string): string {
  const value = payload[key];
  return typeof value === "string" ? value : "";
}
