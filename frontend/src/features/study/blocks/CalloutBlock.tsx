import { InlineMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

import { BlockTitle } from "./typography";

type CalloutBlockProps = {
  block: CanvasBlock;
};

export function CalloutBlock({ block }: CalloutBlockProps) {
  const title = optionalString(block.payload, "title");
  const content = optionalString(block.payload, "content");
  const variant = optionalString(block.payload, "variant") ?? "example";

  return (
    <aside className="rounded-lg border border-edge bg-surface px-5 py-4" data-variant={variant}>
      <BlockTitle className="mb-2">{title}</BlockTitle>
      <InlineMarkdown className="leading-relaxed text-fg-secondary">{content ?? ""}</InlineMarkdown>
    </aside>
  );
}

function optionalString(payload: Record<string, unknown>, key: string): string | undefined {
  const value = payload[key];
  return typeof value === "string" ? value : undefined;
}
