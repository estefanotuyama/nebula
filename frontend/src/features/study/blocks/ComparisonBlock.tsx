import { PhraseMarkdown } from "@/components/Markdown";

import type { CanvasBlock } from "../types";
import { VISUAL_BREAKOUT_INTRINSIC, VISUAL_BREAKOUT_WIDE } from "./containers";
import { optionalString, records } from "./payload";
import { BLOCK_EYEBROW, BLOCK_SUBTITLE, BlockTitle } from "./typography";

type ComparisonBlockProps = {
  block: CanvasBlock;
};

export function ComparisonBlock({ block }: ComparisonBlockProps) {
  const title = optionalString(block.payload, "title");
  const columns = records(block.payload.columns);
  const cards = block.payload.layout === "cards";

  return (
    <section>
      <BlockTitle className="mb-3">{title}</BlockTitle>
      <div
        className={
          cards
            ? `${columns.length > 1 ? VISUAL_BREAKOUT_WIDE : ""} grid grid-cols-[repeat(auto-fit,minmax(min(100%,15rem),1fr))] gap-3`
            : `${VISUAL_BREAKOUT_INTRINSIC} overflow-x-auto rounded-lg border border-edge`
        }
      >
        {cards ? (
          columns.map((column, index) => (
            <ComparisonCard column={column} key={index} />
          ))
        ) : (
          <ComparisonTable columns={columns} />
        )}
      </div>
    </section>
  );
}

function ComparisonCard({ column }: { column: Record<string, unknown> }) {
  return (
    <section className="rounded-lg bg-surface px-5 py-4">
      <h4 className={BLOCK_SUBTITLE}>
        <PhraseMarkdown>{optionalString(column, "label")}</PhraseMarkdown>
      </h4>
      <ComparisonItems column={column} />
    </section>
  );
}

function ComparisonTable({ columns }: { columns: Record<string, unknown>[] }) {
  const dimensions = records(columns[0]?.items);
  return (
    <table className="min-w-full wrap-normal border-collapse text-sm">
      <thead className="bg-surface-2 text-fg">
        <tr>
          <th className="px-4 py-3 text-left" />
          {columns.map((column, index) => (
            <th className="px-4 py-3 text-left font-medium" key={index}>
              <PhraseMarkdown>{optionalString(column, "label")}</PhraseMarkdown>
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="text-fg-secondary">
        {dimensions.map((item, rowIndex) => (
          <tr className="border-t border-edge-faint" key={rowIndex}>
            <th className="px-4 py-3 text-left font-medium text-fg-muted" scope="row">
              <PhraseMarkdown>{optionalString(item, "dimension")}</PhraseMarkdown>
            </th>
            {columns.map((column, columnIndex) => (
              <td className="px-4 py-3" key={columnIndex}>
                <PhraseMarkdown>
                  {optionalString(records(column.items)[rowIndex] ?? {}, "value")}
                </PhraseMarkdown>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ComparisonItems({ column }: { column: Record<string, unknown> }) {
  return (
    <dl className="mt-3 space-y-3">
      {records(column.items).map((item, index) => (
        <div key={index}>
          <dt className={`${BLOCK_EYEBROW} text-fg-muted`}>
            <PhraseMarkdown>{optionalString(item, "dimension")}</PhraseMarkdown>
          </dt>
          <dd className="mt-1 text-sm text-fg-secondary">
            <PhraseMarkdown>{optionalString(item, "value")}</PhraseMarkdown>
          </dd>
        </div>
      ))}
    </dl>
  );
}
