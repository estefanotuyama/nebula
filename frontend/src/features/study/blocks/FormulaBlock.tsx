import { useMemo } from "react";
import katex from "katex";
import "katex/dist/katex.min.css";

import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD } from "./containers";
import { optionalString, records } from "./payload";

type FormulaBlockProps = {
  block: CanvasBlock;
};

export function FormulaBlock({ block }: FormulaBlockProps) {
  const latex = optionalString(block.payload, "latex") ?? "";
  const description = optionalString(block.payload, "description");
  const variables = records(block.payload.variables);
  const formula = useMemo(() => renderLatex(latex, true), [latex]);

  return (
    <section className={BLOCK_CARD}>
      <div
        className="overflow-x-auto text-center text-fg"
        dangerouslySetInnerHTML={{ __html: formula }}
      />
      {description === undefined ? null : (
        <p className="mt-3 text-center text-sm leading-relaxed text-fg-secondary">
          <PhraseMarkdown>{description}</PhraseMarkdown>
        </p>
      )}
      {variables.length === 0 ? null : (
        <dl className="mt-4 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm">
          {variables.map((variable, index) => (
            <div className="flex gap-2" key={index}>
              <dt
                className="font-medium text-fg"
                dangerouslySetInnerHTML={{
                  __html: renderLatex(optionalString(variable, "symbol") ?? "", false),
                }}
              />
              <dd className="text-fg-muted">
                <PhraseMarkdown>{optionalString(variable, "meaning")}</PhraseMarkdown>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

function renderLatex(latex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(latex, {
      displayMode,
      strict: false,
      throwOnError: false,
    });
  } catch {
    return latex;
  }
}
