import type { CanvasBlock } from "../types";
import { optionalString } from "./payload";

type MisconceptionBlockProps = {
  block: CanvasBlock;
};

export function MisconceptionBlock({ block }: MisconceptionBlockProps) {
  return (
    <section className="rounded-lg border border-warning bg-warning-soft px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-warning">
        Common misconception
      </p>
      <h3 className="mt-2 font-heading text-xl text-fg">
        {optionalString(block.payload, "title")}
      </h3>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
        <Explanation
          label="The mistaken belief"
          text={optionalString(block.payload, "wrong")}
        />
        <Explanation
          label="Why it fails"
          text={optionalString(block.payload, "why_wrong")}
        />
        <Explanation
          label="The correct model"
          text={optionalString(block.payload, "correct")}
        />
      </div>
    </section>
  );
}

function Explanation({
  label,
  text,
}: {
  label: string;
  text: string | undefined;
}) {
  return (
    <div>
      <h4 className="text-sm font-medium text-fg">{label}</h4>
      <p className="mt-1 text-sm leading-relaxed text-fg-secondary">{text}</p>
    </div>
  );
}
