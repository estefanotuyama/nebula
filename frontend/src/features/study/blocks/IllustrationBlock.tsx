import { sanitizeIllustrationSvg } from "@/lib/svg";

import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type IllustrationBlockProps = {
  block: CanvasBlock;
};

export function IllustrationBlock({ block }: IllustrationBlockProps) {
  if (block.status === "pending") {
    return (
      <section
        aria-busy="true"
        className="overflow-hidden rounded-lg bg-surface"
        role="status"
      >
        <div className="h-44 animate-pulse bg-surface-2" />
        <p className="px-4 py-3 text-sm text-fg-muted">
          Preparing an intuition illustration…
        </p>
      </section>
    );
  }
  if (block.status === "failed") {
    return (
      <section
        role="alert"
        className="rounded-lg border border-warning bg-warning-soft px-4 py-3 text-warning"
      >
        Couldn’t produce the illustration.
      </section>
    );
  }

  const svg = optionalString(block.payload, "svg");
  const altText = optionalString(block.payload, "alt_text");
  return (
    <figure className="rounded-lg border border-edge bg-surface px-5 py-5">
      {svg ? (
        <div
          role="img"
          aria-label={altText}
          className="[&_svg]:h-auto [&_svg]:w-full flex justify-center overflow-hidden rounded-md bg-bg-elev"
          dangerouslySetInnerHTML={{ __html: sanitizeIllustrationSvg(svg) }}
        />
      ) : (
        <div
          aria-label={altText}
          className="flex h-44 items-center justify-center rounded-md bg-bg-elev text-sm text-fg-muted"
        >
          Illustration unavailable
        </div>
      )}
      <figcaption className="mt-3">
        <h3 className="font-medium text-fg">
          {optionalString(block.payload, "title")}
        </h3>
        <p className="mt-1 text-sm leading-relaxed text-fg-secondary">
          {optionalString(block.payload, "description")}
        </p>
      </figcaption>
    </figure>
  );
}
