import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type ImageBlockProps = {
  block: CanvasBlock;
};

export function ImageBlock({ block }: ImageBlockProps) {
  const url = optionalString(block.payload, "url") ?? "";
  const altText = optionalString(block.payload, "alt_text") ?? "";
  const explanation = optionalString(block.payload, "explanation");

  return (
    <figure className="overflow-hidden rounded-lg border border-edge bg-surface">
      <img
        alt={altText}
        className="max-h-[32rem] w-full object-contain"
        src={url}
      />
      <figcaption className="px-4 py-3 text-sm leading-relaxed text-fg-secondary">
        <PhraseMarkdown>{explanation ?? altText}</PhraseMarkdown>
      </figcaption>
    </figure>
  );
}
