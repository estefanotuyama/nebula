import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";
import { BLOCK_SUBTITLE, BlockTitle } from "./typography";

type TimelineBlockProps = {
  block: CanvasBlock;
};

export function TimelineBlock({ block }: TimelineBlockProps) {
  const title = optionalString(block.payload, "title");
  const steps = records(block.payload.steps);
  const horizontal = block.payload.orientation === "horizontal";

  return (
    <section>
      <BlockTitle className="mb-4">{title}</BlockTitle>
      <ol
        className={
          horizontal ? "grid gap-3 md:grid-cols-2 lg:grid-cols-3" : "space-y-3"
        }
      >
        {steps.map((step, index) => (
          <li
            className="flex gap-3 rounded-lg bg-surface px-4 py-3"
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
