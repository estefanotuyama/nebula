import type { CanvasBlock, JsonRecord, SourceStatusView } from "./types";

// The types the compose brief tells the Composer to invent rather than draw from a source. They get
// their own wording so an unsourced analogy reads as the block working as intended, while an
// unsourced table reads as what it is: a checkable claim nothing in the deck backs.
const INVENTED_BY_DESIGN = new Set(["analogy", "misconception", "worked_example", "illustration"]);

// Counted from what the canvas actually cites, never from what happens to be attached. A deck can
// be uploaded, parsed and never drawn on -- and a resting mark that reads "Grounded in 1 source"
// over blocks the lens then labels "From the tutor's own knowledge" is the one failure this whole
// surface exists to prevent: an always-on claim the on-demand detail contradicts.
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

// Spec §254: source-derived blocks carry `source_refs`, supplemental knowledge is marked as such.
// Every block answers, including the ungrounded ones — silence about those is exactly what makes
// the mark on the grounded ones unreadable.
export function blockProvenance(block: CanvasBlock, sources: SourceStatusView[]): string {
  if (block.source_refs.length === 0) {
    return INVENTED_BY_DESIGN.has(block.type)
      ? "Made by the tutor to explain"
      : "From the tutor’s own knowledge";
  }
  return `From ${citation(block.source_refs, sources)}`;
}

// `SourceRef` is `{source_id, page_number}` — page granularity, no span, so the page is as fine as
// this can honestly get.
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
