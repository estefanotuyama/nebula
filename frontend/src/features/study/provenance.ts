import type { CanvasBlock, JsonRecord, SourceStatusView } from "./types";

// These block types are intentionally synthesized rather than source-derived.
const INVENTED_BY_DESIGN = new Set(["analogy", "misconception", "worked_example", "illustration"]);

// Count sources cited by the canvas, not merely attached to the study.
export function citedSourceCount(blocks: CanvasBlock[]): number {
  const cited = new Set<string>();
  for (const block of blocks) {
    for (const ref of block.source_refs) {
      if (typeof ref.source_id === "string") {
        cited.add(ref.source_id);
      }
    }
  }
  return cited.size;
}

// Every block receives an explicit provenance label.
export function blockProvenance(block: CanvasBlock, sources: SourceStatusView[]): string {
  if (block.source_refs.length === 0) {
    return INVENTED_BY_DESIGN.has(block.type)
      ? "Made by the tutor to explain"
      : "From the tutor’s own knowledge";
  }
  return `From ${citation(block.source_refs, sources)}`;
}

function citation(refs: JsonRecord[], sources: SourceStatusView[]): string {
  const pagesByFilename = new Map<string, number[]>();
  for (const ref of refs) {
    const sourceId = typeof ref.source_id === "string" ? ref.source_id : null;
    const filename = sources.find((source) => source.id === sourceId)?.filename ?? "a source";
    const pages = pagesByFilename.get(filename) ?? [];
    if (typeof ref.page_number === "number") {
      pages.push(ref.page_number);
    }
    pagesByFilename.set(filename, pages);
  }
  return [...pagesByFilename]
    .map(([filename, pages]) => (pages.length === 0 ? filename : `${filename}, ${pageList(pages)}`))
    .join("; ");
}

function pageList(pages: number[]): string {
  const distinct = [...new Set(pages)].sort((left, right) => left - right);
  return `${distinct.length === 1 ? "page" : "pages"} ${distinct.join(", ")}`;
}
