import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

type HeadingBlockProps = {
  block: CanvasBlock;
};

export function HeadingBlock({ block }: HeadingBlockProps) {
  const text = readString(block.payload, "text");
  const level = readHeadingLevel(block.payload.level);
  const Heading = `h${level}` as "h1" | "h2" | "h3";
  const className = {
    1: "font-heading text-4xl tracking-tight text-fg",
    2: "font-heading text-3xl tracking-tight text-fg",
    3: "font-heading text-2xl tracking-tight text-fg",
  }[level];

  return (
    <Heading className={className}>
      <PhraseMarkdown>{text}</PhraseMarkdown>
    </Heading>
  );
}

function readHeadingLevel(value: unknown): 1 | 2 | 3 {
  if (value === 1 || value === 2 || value === 3) {
    return value;
  }
  return 2;
}

function readString(payload: Record<string, unknown>, key: string): string {
  const value = payload[key];
  return typeof value === "string" ? value : "";
}
