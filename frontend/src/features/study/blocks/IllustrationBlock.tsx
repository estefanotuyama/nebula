import { NebulaMark } from "@/components/NebulaMark";
import { illustrationCeiling, sanitizeIllustrationSvg } from "@/lib/svg";
import { cn } from "@/lib/utils";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD_BLEED, VISUAL_BREAKOUT_INTRINSIC } from "./containers";
import { optionalString } from "./payload";
import { BlockTitle } from "./typography";

type IllustrationBlockProps = {
  block: CanvasBlock;
  arrived?: boolean;
};

export function IllustrationBlock({ block, arrived = false }: IllustrationBlockProps) {
  const svg = optionalString(block.payload, "svg");
  const altText = optionalString(block.payload, "alt_text");
  const drawing =
    svg === undefined ? null : sanitizeIllustrationSvg(svg) || null;
  if (block.status === "pending" && drawing === null) {
    return (
      <section
        aria-busy="true"
        className={`${BLOCK_CARD_BLEED} overflow-hidden`}
        role="status"
      >
        <div className="flex h-44 items-center justify-center bg-surface-2 text-fg-muted">
          <NebulaMark mode="composing" size={28} />
        </div>
        <p className="px-4 py-3 text-sm">
          <span className="shimmer-text">Preparing an illustration…</span>
        </p>
      </section>
    );
  }
  // The figure may shrink an authored drawing but never enlarge it past its viewBox.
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
          className={cn(
            VISUAL_BREAKOUT_INTRINSIC,
            "[&_svg]:h-auto [&_svg]:w-full flex justify-center overflow-hidden rounded-md bg-bg-elev",
            // A newly finished drawing sketches in; a pending revision keeps its previous drawing still.
            arrived && block.status !== "pending" && "motion-reveal",
          )}
          dangerouslySetInnerHTML={{ __html: drawing }}
          style={ceiling === null ? undefined : { width: `${ceiling}px` }}
        />
      )}
      <figcaption className="mt-3">
        <BlockTitle>{optionalString(block.payload, "title")}</BlockTitle>
        {block.status === "pending" ? (
          <p className="mt-1 text-sm text-fg-muted" role="status">
            Updating illustration…
          </p>
        ) : null}
      </figcaption>
    </figure>
  );
}
