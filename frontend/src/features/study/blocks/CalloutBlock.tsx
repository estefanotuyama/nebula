import { InlineMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

import { BLOCK_CARD } from "./containers";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type CalloutBlockProps = {
  block: CanvasBlock;
};

// The schema has declared four variants since the block shipped and the renderer styled none of
// them, so a callout the tutor marked `warning` came out pixel-identical to one it marked `example`.
// The variant reads as a word first and a hue second -- the same eyebrow every other tinted block on
// the canvas uses (UX.md 7.4), which is what keeps the distinction in greyscale and in a screen
// reader. `warning` takes the rose content ramp rather than amber: a trap in the material is the
// lesson teaching, and amber means the software broke (1.1, and the misconception block's ruling).
const VARIANTS: Record<string, { label: string; tone: string }> = {
  definition: { label: "Definition", tone: "text-info" },
  warning: { label: "Watch out", tone: "text-study-rose" },
  tip: { label: "Tip", tone: "text-study-gold" },
  example: { label: "Example", tone: "text-brand" },
};

export function CalloutBlock({ block }: CalloutBlockProps) {
  const title = optionalString(block.payload, "title");
  const content = optionalString(block.payload, "content");
  const variant = optionalString(block.payload, "variant") ?? "example";
  const { label, tone } = VARIANTS[variant] ?? VARIANTS.example;

  return (
    <aside className={BLOCK_CARD} data-variant={variant}>
      <p className={`${BLOCK_EYEBROW} ${tone}`}>{label}</p>
      <BlockTitle className="mt-2">{title}</BlockTitle>
      <InlineMarkdown className="mt-2 max-w-[75ch] leading-relaxed text-fg-secondary">
        {content ?? ""}
      </InlineMarkdown>
    </aside>
  );
}

function optionalString(payload: Record<string, unknown>, key: string): string | undefined {
  const value = payload[key];
  return typeof value === "string" ? value : undefined;
}
