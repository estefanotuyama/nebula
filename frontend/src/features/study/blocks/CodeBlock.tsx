import type { CanvasBlock } from "../types";

type CodeBlockProps = {
  block: CanvasBlock;
};

export function CodeBlock({ block }: CodeBlockProps) {
  const title = optionalString(block.payload, "title");
  const explanation = optionalString(block.payload, "explanation");
  const language = optionalString(block.payload, "language") ?? "text";
  const code = optionalString(block.payload, "code") ?? "";

  return (
    <section className="overflow-hidden rounded-lg border border-edge bg-bg-deep">
      <div className="flex items-center justify-between border-b border-edge px-4 py-2 text-sm text-fg-muted">
        <span>{title ?? "Code"}</span>
        <span className="font-mono text-xs">{language}</span>
      </div>
      <pre className="overflow-x-auto p-4 text-sm leading-relaxed text-fg">
        <code>{code}</code>
      </pre>
      {explanation === undefined ? null : <p className="px-4 pb-4 text-sm leading-relaxed text-fg-secondary">{explanation}</p>}
    </section>
  );
}

function optionalString(payload: Record<string, unknown>, key: string): string | undefined {
  const value = payload[key];
  return typeof value === "string" ? value : undefined;
}
