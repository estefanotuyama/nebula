import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";

type PlanBlockProps = {
  block: CanvasBlock;
};

export function PlanBlock({ block }: PlanBlockProps) {
  return (
    <section className="rounded-lg border border-edge bg-surface px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-brand">
        Learning plan
      </p>
      <h3 className="mt-2 font-heading text-2xl text-fg">
        {optionalString(block.payload, "title")}
      </h3>
      <ol className="mt-4 space-y-3">
        {records(block.payload.items).map((item, index) => (
          <li
            className="flex gap-3"
            key={optionalString(item, "item_key") ?? index}
          >
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-2 text-xs text-fg-muted">
              {index + 1}
            </span>
            <div>
              <div className="flex items-center gap-2">
                <h4 className="font-medium text-fg">
                  {optionalString(item, "title")}
                </h4>
                <span className="text-xs text-fg-muted">
                  {optionalString(item, "status")?.replace("_", " ")}
                </span>
              </div>
              <p className="mt-1 text-sm text-fg-secondary">
                {optionalString(item, "objective")}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
