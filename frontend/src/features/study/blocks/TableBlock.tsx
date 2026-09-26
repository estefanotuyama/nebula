import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD_BLEED, VISUAL_BREAKOUT_INTRINSIC } from "./containers";
import { optionalString, records } from "./payload";
import { BlockTitle } from "./typography";

type TableBlockProps = {
  block: CanvasBlock;
};

export function TableBlock({ block }: TableBlockProps) {
  const title = optionalString(block.payload, "title");
  const columns = Array.isArray(block.payload.columns)
    ? block.payload.columns.filter(
        (value): value is string => typeof value === "string",
      )
    : [];
  const rows = records(block.payload.rows);

  return (
    <section>
      <BlockTitle className="mb-3">{title}</BlockTitle>
      <div className={`${VISUAL_BREAKOUT_INTRINSIC} ${BLOCK_CARD_BLEED} overflow-x-auto`}>
        <table className="w-full wrap-normal border-collapse text-left text-sm">
          <thead className="border-b border-edge bg-surface-2 text-fg">
            <tr>
              {columns.map((column) => (
                <th className="px-4 py-3 font-medium" key={column}>
                  <PhraseMarkdown>{column}</PhraseMarkdown>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="text-fg-secondary">
            {rows.map((row, index) => {
              const cells = Array.isArray(row.cells) ? row.cells : [];
              return (
                <tr
                  className="border-b border-edge-faint last:border-0"
                  key={index}
                >
                  {cells.map((cell, cellIndex) => (
                    <td className="px-4 py-3" key={cellIndex}>
                      <PhraseMarkdown>{typeof cell === "string" ? cell : ""}</PhraseMarkdown>
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
