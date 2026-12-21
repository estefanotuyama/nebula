import { PhraseMarkdown } from "@/components/Markdown";
import { cn } from "@/lib/utils";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD } from "./containers";
import { optionalString } from "./payload";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type MisconceptionBlockProps = {
  block: CanvasBlock;
};

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  return (
    <section className={BLOCK_CARD}>
      <p className={`${BLOCK_EYEBROW} text-study-rose`}>Common misconception</p>
      <BlockTitle className="mt-2">{optionalString(block.payload, "title")}</BlockTitle>
      <div className="mt-4">
        <Explanation
          label="The mistaken belief"
          text={optionalString(block.payload, "wrong")}
        />
        <Explanation
          label="Why it fails"
          text={optionalString(block.payload, "why_wrong")}
        />
        <Explanation
          emphasized
          label="The correct model"
          text={optionalString(block.payload, "correct")}
        />
      </div>
    </section>
  );
}

function Explanation({
  emphasized = false,
  label,
  text,
}: {
  emphasized?: boolean;
  label: string;
  text: string | undefined;
}) {
  return (
    <div className="grid items-baseline gap-x-4 gap-y-1 border-t border-edge-faint py-3 last:pb-0 @md:grid-cols-[9rem_minmax(0,1fr)]">
      <h4 className="text-sm text-fg-muted">{label}</h4>
      <p className={cn("leading-relaxed", emphasized ? "text-fg" : "text-fg-secondary")}>
        <PhraseMarkdown>{text}</PhraseMarkdown>
      </p>
    </div>
  );
}
