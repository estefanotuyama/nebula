import { useEffect, useState } from "react";
import { codeToHtml } from "shiki";

import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type CodeBlockProps = { block: CanvasBlock };

// github-dark paints tokens in Primer hex. Canvas content may use color (UX.md §1.1) but only
// through the token system, so the highlighter's palette is rewritten onto the study-accent / fg
// ramps. The block chrome (header, hairline, well) stays on the existing surface/fg tokens.
const GITHUB_DARK_TO_TOKEN: Record<string, string> = {
  "#24292e": "transparent",
  "#2f363d": "var(--fg-muted)",
  "#6a737d": "var(--fg-muted)",
  "#d1d5da": "var(--fg-secondary)",
  "#e1e4e8": "var(--fg)",
  "#f97583": "var(--study-accent-rose)",
  "#fdaeb7": "var(--study-accent-rose)",
  "#79b8ff": "var(--study-accent-periwinkle)",
  "#9ecbff": "var(--study-accent-cyan)",
  "#dbedff": "var(--study-accent-cyan)",
  "#b392f0": "var(--study-accent-lilac)",
  "#85e89d": "var(--study-accent-mint)",
  "#ffab70": "var(--study-accent-apricot)",
};

export function CodeBlock({ block }: CodeBlockProps) {
  const title = optionalString(block.payload, "title");
  const explanation = optionalString(block.payload, "explanation");
  const language = optionalString(block.payload, "language") ?? "text";
  const code = optionalString(block.payload, "code") ?? "";
  const [highlighted, setHighlighted] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setHighlighted(null);
    void codeToHtml(code, {
      lang: language,
      theme: "github-dark",
      colorReplacements: GITHUB_DARK_TO_TOKEN,
    })
      .then((html) => {
        if (active) setHighlighted(html);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [code, language]);

  return (
    // The card rule's one exception (./containers): this fill is a step *below* the canvas, so there
    // is no elevation to read and the hairline is the only boundary the block has.
    <section className="overflow-hidden rounded-lg border border-edge bg-bg-deep">
      <div className="flex items-center justify-between border-b border-edge px-4 py-2 text-sm text-fg-muted">
        <span>{title === undefined ? "Code" : <PhraseMarkdown>{title}</PhraseMarkdown>}</span>
        <span className="font-mono text-xs">{language}</span>
      </div>
      {highlighted === null ? (
        <pre className="overflow-x-auto p-4 text-sm leading-relaxed text-fg">
          <code>{code}</code>
        </pre>
      ) : (
        <div
          className="overflow-x-auto p-4 text-sm leading-relaxed text-fg [&_pre]:m-0 [&_pre]:bg-transparent"
          dangerouslySetInnerHTML={{ __html: highlighted }}
        />
      )}
      {explanation === undefined ? null : (
        <p className="px-4 pb-4 text-sm leading-relaxed text-fg-secondary">
          <PhraseMarkdown>{explanation}</PhraseMarkdown>
        </p>
      )}
    </section>
  );
}
