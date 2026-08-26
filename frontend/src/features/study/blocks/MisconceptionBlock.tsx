import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type MisconceptionBlockProps = {
  block: CanvasBlock;
};

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  return (
    // Rose, not amber: amber is the semantic failure state, and a block saying "this block could not
    // be produced" wore the identical border and fill. A misconception is canvas content -- a trap
    // the lesson raises on purpose -- so it takes a content ramp (UX.md 1.1) and leaves the failure
    // state to say only that the software broke.
    <section className="rounded-lg border border-study-rose-line bg-study-rose-soft px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-study-rose">
        Common misconception
      </p>
      <h3 className="mt-2 font-heading text-xl text-fg">
        <PhraseMarkdown>{optionalString(block.payload, "title")}</PhraseMarkdown>
      </h3>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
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
      <h4 className="text-sm font-medium text-fg">{label}</h4>
      <p className="mt-1 text-sm leading-relaxed text-fg-secondary">
        <PhraseMarkdown>{text}</PhraseMarkdown>
      </p>
    </div>
  );
}
