import { NebulaMark } from "@/components/NebulaMark";
import { illustrationSize, sanitizeIllustrationSvg } from "@/lib/svg";
import { cn } from "@/lib/utils";

import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";
import { BlockTitle } from "./typography";

type IllustrationBlockProps = {
  block: CanvasBlock;
  arrived?: boolean;
};

// Close to a typical drawing's proportions, so the frame barely moves when one lands.
const RESERVED_HEIGHT = "50%";

export function IllustrationBlock({ block, arrived = false }: IllustrationBlockProps) {
  const svg = optionalString(block.payload, "svg");
  const altText = optionalString(block.payload, "alt_text");
  const drawing =
    svg === undefined ? null : sanitizeIllustrationSvg(svg) || null;
  const size = drawing === null ? null : illustrationSize(drawing);
  const pending = block.status === "pending";
  // Padding resolves against the frame's width, so the height follows the drawing at any width.
  const height =
    size === null
      ? RESERVED_HEIGHT
      : `min(${((size.height / size.width) * 100).toFixed(2)}%, ${size.height}px)`;

  return (
    <figure>
      <div
        className="illustration-frame rounded-xl bg-bg-elev"
        style={{ paddingBottom: height }}
      >
        {drawing !== null ? (
          <div
            aria-label={altText}
            // A finished drawing fades in; a pending revision keeps its previous drawing still.
            className={cn(
              "mx-auto max-w-full [&_svg]:h-auto [&_svg]:w-full",
              arrived && block.status === "active" && "motion-draw",
            )}
            dangerouslySetInnerHTML={{ __html: drawing }}
            role="img"
            // The figure may shrink an authored drawing but never enlarge it past its viewBox.
            style={size === null ? undefined : { width: `${size.width}px` }}
          />
        ) : pending ? (
          <div
            aria-busy="true"
            className="flex flex-col items-center justify-center gap-3 text-fg-muted"
            role="status"
          >
            <NebulaMark mode="composing" size={28} />
            <span className="shimmer-text text-sm">Preparing an illustration…</span>
          </div>
        ) : (
          <div
            aria-label={altText}
            className="flex items-center justify-center text-sm text-fg-muted"
          >
            Illustration unavailable
          </div>
        )}
      </div>
      <figcaption className="mt-3">
        <BlockTitle>{optionalString(block.payload, "title")}</BlockTitle>
        {pending && drawing !== null ? (
          <p className="mt-1 text-sm text-fg-muted" role="status">
            Updating illustration…
          </p>
        ) : null}
      </figcaption>
    </figure>
  );
}
