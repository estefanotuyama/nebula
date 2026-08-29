import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD } from "./containers";
import { optionalString, records } from "./payload";
import { BLOCK_EYEBROW, BlockTitle } from "./typography";

type AnalogyBlockProps = {
  block: CanvasBlock;
};

export function AnalogyBlock({ block }: AnalogyBlockProps) {
  const baseDomain = optionalString(block.payload, "base_domain");
  const targetDomain = optionalString(block.payload, "target_domain");
  const breaks = optionalString(block.payload, "breaks");

  return (
    <section className={BLOCK_CARD}>
      <p className={`${BLOCK_EYEBROW} text-brand`}>Analogy</p>
      <BlockTitle className="mt-2">{optionalString(block.payload, "title")}</BlockTitle>
      <div className="analogy-grid mt-4 gap-3 text-sm">
        <h4 className="text-fg-muted">
          <PhraseMarkdown>{baseDomain}</PhraseMarkdown>
        </h4>
        <span aria-hidden="true" className="analogy-arrow text-brand">
          →
        </span>
        <h4 className="analogy-target text-right text-fg-muted">
          <PhraseMarkdown>{targetDomain}</PhraseMarkdown>
        </h4>
        {records(block.payload.mappings).map((mapping, index) => (
          <Mapping mapping={mapping} key={index} />
        ))}
      </div>
      {breaks === undefined ? null : (
        <p className="mt-4 border-t border-edge-faint pt-3 text-sm leading-relaxed text-fg-secondary">
          <span className="font-medium text-study-rose">Where it breaks: </span>
          <PhraseMarkdown>{breaks}</PhraseMarkdown>
        </p>
      )}
    </section>
  );
}

function Mapping({ mapping }: { mapping: Record<string, unknown> }) {
  return (
    <>
      <p className="text-fg-secondary">
        <PhraseMarkdown>{optionalString(mapping, "base")}</PhraseMarkdown>
      </p>
      <span aria-hidden="true" className="analogy-arrow text-fg-muted">
        →
      </span>
      <p className="analogy-target text-right text-fg-secondary">
        <PhraseMarkdown>{optionalString(mapping, "target")}</PhraseMarkdown>
      </p>
    </>
  );
}
