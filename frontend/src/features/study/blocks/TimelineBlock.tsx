import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD_BLEED } from "./containers";
import { optionalString, records } from "./payload";
import { BLOCK_SUBTITLE, BlockTitle } from "./typography";

type TimelineBlockProps = {
  block: CanvasBlock;
};

export function TimelineBlock({ block }: TimelineBlockProps) {
  const title = optionalString(block.payload, "title");
  const steps = records(block.payload.steps);
  // The column fits two steps side by side; more would wrap and break the sequence.
  const sideBySide = block.payload.orientation === "horizontal" && steps.length === 2;

  return (
    <section>
      <BlockTitle className="mb-4">{title}</BlockTitle>
      <ol
        className={
          sideBySide
            ? "grid grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))] gap-3"
            : "space-y-3"
        }
      >
        {steps.map((step, index) => (
          <li
            className={`${BLOCK_CARD_BLEED} flex gap-3 px-4 py-3`}
            key={index}
          >
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-soft text-xs text-brand">
              {index + 1}
            </span>
            <div>
              <h4 className={BLOCK_SUBTITLE}>
                <PhraseMarkdown>{optionalString(step, "label")}</PhraseMarkdown>
              </h4>
              <p className="mt-1 text-sm leading-relaxed text-fg-secondary">
                <PhraseMarkdown>{optionalString(step, "description")}</PhraseMarkdown>
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
