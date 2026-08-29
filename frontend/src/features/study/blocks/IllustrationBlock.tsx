import { PhraseMarkdown } from "@/components/Markdown";
import { illustrationCeiling, sanitizeIllustrationSvg } from "@/lib/svg";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD_BLEED, VISUAL_BREAKOUT_INTRINSIC } from "./containers";
import { optionalString } from "./payload";
import { BlockTitle } from "./typography";

type IllustrationBlockProps = {
  block: CanvasBlock;
};

export function IllustrationBlock({ block }: IllustrationBlockProps) {
  if (block.status === "pending") {
    return (
      <section
        aria-busy="true"
        className={`${BLOCK_CARD_BLEED} overflow-hidden`}
        role="status"
      >
        <div className="h-44 animate-pulse bg-surface-2" />
        <p className="px-4 py-3 text-sm text-fg-muted">
          Preparing an intuition illustration…
        </p>
      </section>
    );
  }
  const svg = optionalString(block.payload, "svg");
  const altText = optionalString(block.payload, "alt_text");
  // A payload that sanitizes down to nothing is the same to the learner as no payload at all.
  const drawing = svg === undefined ? null : sanitizeIllustrationSvg(svg) || null;
  // The figure may shrink a drawing to fit the pane; it may never enlarge one. Past 1x the viewBox
  // every authored size scales with it, and at 2.14x a 16-unit label outranked the lesson's own h1.
  const ceiling = drawing === null ? null : illustrationCeiling(drawing);
  return (
    <figure>
      {drawing === null ? (
        <div
          aria-label={altText}
          className="flex h-44 items-center justify-center rounded-lg bg-surface text-sm text-fg-muted"
        >
          Illustration unavailable
        </div>
      ) : (
        <div
          role="img"
          aria-label={altText}
          className={`${VISUAL_BREAKOUT_INTRINSIC} [&_svg]:h-auto [&_svg]:w-full flex justify-center overflow-hidden rounded-md bg-bg-elev`}
          dangerouslySetInnerHTML={{ __html: drawing }}
          style={ceiling === null ? undefined : { width: `${ceiling}px` }}
        />
      )}
      <figcaption className="mt-3">
        <BlockTitle>{optionalString(block.payload, "title")}</BlockTitle>
        <p className="mt-1 text-sm leading-relaxed text-fg-secondary">
          <PhraseMarkdown>{optionalString(block.payload, "description")}</PhraseMarkdown>
        </p>
      </figcaption>
    </figure>
  );
}
