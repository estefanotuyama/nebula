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
  const formula = useMemo(() => renderLatex(oneStepPerLine(latex), true), [latex]);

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

/** A chain of formulas separated by `\\qquad` outgrows the column, so each step gets its own line. */
function oneStepPerLine(latex: string): string {
  if (!latex.includes("\\qquad") || /\\begin|\\\\/.test(latex)) {
    return latex;
  }
  const steps = [""];
  let depth = 0;
  for (const [token] of latex.matchAll(/\\[a-zA-Z]+|\\.|[\s\S]/g)) {
    if (token === "\\qquad" && depth === 0) {
      steps.push("");
      continue;
    }
    if (token === "{" || token === "\\left") depth += 1;
    if (token === "}" || token === "\\right") depth -= 1;
    steps[steps.length - 1] += token;
  }
  const lines = steps.map((step) => step.trim().replace(/[,;]$/, "")).filter((step) => step !== "");
  return `\\begin{gathered}${lines.join("\\\\[0.9em]")}\\end{gathered}`;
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
