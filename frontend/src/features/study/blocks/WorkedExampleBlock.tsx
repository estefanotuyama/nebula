import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";

type WorkedExampleBlockProps = {
  block: CanvasBlock;
};

export function WorkedExampleBlock({ block }: WorkedExampleBlockProps) {
  const title = optionalString(block.payload, "title") ?? "Worked example";
  const problem = optionalString(block.payload, "problem");
  const takeaway = optionalString(block.payload, "takeaway");

  return (
    <section className="rounded-lg bg-surface px-5 py-5">
      <h3 className="font-heading text-2xl text-fg">
        <PhraseMarkdown>{title}</PhraseMarkdown>
      </h3>
      {problem === undefined ? null : (
        <p className="mt-2 leading-relaxed text-fg-secondary">
          <PhraseMarkdown>{problem}</PhraseMarkdown>
        </p>
      )}
      <ol className="mt-5 space-y-4">
        {records(block.payload.subgoals).map((subgoal, subgoalIndex) => (
          <li key={subgoalIndex}>
            <h4 className="text-sm font-medium uppercase tracking-wide text-brand">
              <PhraseMarkdown>{optionalString(subgoal, "label")}</PhraseMarkdown>
            </h4>
            <ol className="mt-2 space-y-2 border-l border-edge pl-4">
              {records(subgoal.steps).map((step, stepIndex) => (
                <li key={stepIndex}>
                  <p className="text-sm font-medium text-fg">
                    <PhraseMarkdown>{optionalString(step, "action")}</PhraseMarkdown>
                  </p>
                  <p className="mt-1 text-sm leading-relaxed text-fg-muted">
                    <PhraseMarkdown>{optionalString(step, "reasoning")}</PhraseMarkdown>
                  </p>
                </li>
              ))}
            </ol>
          </li>
        ))}
      </ol>
      {takeaway === undefined ? null : (
        <p className="mt-5 rounded-md bg-bg-elev px-4 py-3 text-sm text-fg-secondary">
          <span className="font-medium text-fg">Takeaway: </span>
          <PhraseMarkdown>{takeaway}</PhraseMarkdown>
        </p>
      )}
    </section>
  );
}
