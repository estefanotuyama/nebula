import { InlineMarkdown, PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

type CalloutBlockProps = {
  block: CanvasBlock;
};

export function CalloutBlock({ block }: CalloutBlockProps) {
  const title = optionalString(block.payload, "title");
  const content = optionalString(block.payload, "content");
  const variant = optionalString(block.payload, "variant") ?? "example";

  return (
    <aside className="rounded-lg border border-edge bg-surface px-5 py-4" data-variant={variant}>
      {title === undefined ? null : (
        <h3 className="mb-2 font-medium text-fg">
          <PhraseMarkdown>{title}</PhraseMarkdown>
        </h3>
      )}
      <InlineMarkdown className="leading-relaxed text-fg-secondary">{content ?? ""}</InlineMarkdown>
    </aside>
  );
}

function optionalString(payload: Record<string, unknown>, key: string): string | undefined {
  const value = payload[key];
  return typeof value === "string" ? value : undefined;
}
