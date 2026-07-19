import type { CanvasBlock } from "../types";
import { optionalString, records } from "./payload";

type AnalogyBlockProps = {
  block: CanvasBlock;
};

export function AnalogyBlock({ block }: AnalogyBlockProps) {
  const baseDomain = optionalString(block.payload, "base_domain");
  const targetDomain = optionalString(block.payload, "target_domain");
  const breaks = optionalString(block.payload, "breaks");

  return (
    <section className="rounded-lg bg-surface px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-brand">
        Analogy
      </p>
      <h3 className="mt-2 font-heading text-2xl text-fg">
        {optionalString(block.payload, "title")}
      </h3>
      <div className="mt-4 grid grid-cols-[1fr_auto_1fr] gap-3 text-sm">
        <h4 className="text-fg-muted">{baseDomain}</h4>
        <span aria-hidden="true" className="text-brand">
          →
        </span>
        <h4 className="text-right text-fg-muted">{targetDomain}</h4>
        {records(block.payload.mappings).map((mapping, index) => (
          <Mapping mapping={mapping} key={index} />
        ))}
      </div>
      {breaks === undefined ? null : (
        <p className="mt-4 border-t border-edge-faint pt-3 text-sm leading-relaxed text-fg-secondary">
          <span className="font-medium text-warning">Where it breaks: </span>
          {breaks}
        </p>
      )}
    </section>
  );
}

function Mapping({ mapping }: { mapping: Record<string, unknown> }) {
  return (
    <>
      <p className="text-fg-secondary">{optionalString(mapping, "base")}</p>
      <span aria-hidden="true" className="text-fg-muted">
        →
      </span>
      <p className="text-right text-fg-secondary">
        {optionalString(mapping, "target")}
      </p>
    </>
  );
}
