import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { VISUAL_BREAKOUT_WIDE } from "./containers";
import { optionalString } from "./payload";
import { BLOCK_EYEBROW, BLOCK_SUBTITLE, BlockTitle } from "./typography";

type MisconceptionBlockProps = {
  block: CanvasBlock;
};

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  return (
    // Rose, not amber: amber is the semantic failure state, and a block saying "this block could not
    // be produced" wore the identical border and fill. A misconception is canvas content -- a trap
    // the lesson raises on purpose -- so it takes a content ramp (UX.md 1.1) and leaves the failure
    // state to say only that the software broke.
    <section>
      <p className={`${BLOCK_EYEBROW} text-study-rose`}>Common misconception</p>
      <BlockTitle className="mt-2">{optionalString(block.payload, "title")}</BlockTitle>
      <div
        className={`${VISUAL_BREAKOUT_WIDE} mt-4 grid grid-cols-[repeat(auto-fit,minmax(min(100%,12rem),1fr))] gap-4 rounded-lg border border-study-rose-line bg-study-rose-soft px-5 py-4`}
      >
        <Explanation
          label="The mistaken belief"
          text={optionalString(block.payload, "wrong")}
        />
        <Explanation
          label="Why it fails"
          text={optionalString(block.payload, "why_wrong")}
        />
        <Explanation
          label="The correct model"
          text={optionalString(block.payload, "correct")}
        />
      </div>
    </section>
  );
}

function Explanation({
  label,
  text,
}: {
  label: string;
  text: string | undefined;
}) {
  return (
    <div>
      <h4 className={BLOCK_SUBTITLE}>{label}</h4>
      <p className="mt-1 text-sm leading-relaxed text-fg-secondary">
        <PhraseMarkdown>{text}</PhraseMarkdown>
      </p>
    </div>
  );
}
