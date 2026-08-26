import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD_BLEED } from "./containers";
import { optionalString } from "./payload";

type ImageBlockProps = {
  block: CanvasBlock;
};

export function ImageBlock({ block }: ImageBlockProps) {
  const url = optionalString(block.payload, "url") ?? "";
  const altText = optionalString(block.payload, "alt_text") ?? "";
  const explanation = optionalString(block.payload, "explanation");

  return (
    <figure className={`${BLOCK_CARD_BLEED} overflow-hidden`}>
      <img
        alt={altText}
        className="max-h-[32rem] max-w-full object-contain"
        src={url}
      />
      <figcaption className="px-4 py-3 text-sm leading-relaxed text-fg-secondary">
        <PhraseMarkdown>{explanation ?? altText}</PhraseMarkdown>
      </figcaption>
    </figure>
  );
}
