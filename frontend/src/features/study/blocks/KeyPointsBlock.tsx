import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";

import { BLOCK_CARD } from "./containers";
import { BlockTitle } from "./typography";

type KeyPointsBlockProps = {
  block: CanvasBlock;
};

export function KeyPointsBlock({ block }: KeyPointsBlockProps) {
  const title = optionalString(block.payload, "title");
  const items = Array.isArray(block.payload.items) ? block.payload.items.filter(isRecord) : [];

  return (
    <section className={BLOCK_CARD}>
      <BlockTitle className="mb-3">{title}</BlockTitle>
      <ul className="space-y-2 text-fg-secondary">
        {items.map((item, index) => (
          <li className="flex gap-3" key={`${String(item.text)}-${index}`}>
            <span aria-hidden="true" className="text-brand">•</span>
            <span>
              <PhraseMarkdown>{typeof item.text === "string" ? item.text : ""}</PhraseMarkdown>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function optionalString(payload: Record<string, unknown>, key: string): string | undefined {
  const value = payload[key];
  return typeof value === "string" ? value : undefined;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
