import { PhraseMarkdown } from "@/components/Markdown";
import { cn } from "@/lib/utils";

// UX.md 7.4: the canvas has one type system, and a block's tier is decided by what a string *is*, never
// by which block it belongs to. The lesson's hierarchy belongs to its `heading` blocks; every other
// block is their sibling, so there is exactly one block-title tier and nothing to derive.
//
//   eyebrow  — names the block's *kind*, a fixed word the renderer supplies. 1.2's section label.
//   title    — names *this* block. Serif, one step under the smallest document heading (h3, 24px),
//              so a figure caption can never tie with a section of the lesson.
//   subtitle — names a part inside a block: a step, an item, a card, an event.
//
// Column and row headers belong to their table, not here, and emphasised prose is prose.

export const BLOCK_EYEBROW = "text-[11px] font-medium uppercase tracking-[0.14em]";
export const BLOCK_TITLE = "font-heading text-xl text-fg";
export const BLOCK_SUBTITLE = "text-base font-medium text-fg";

type BlockTitleProps = {
  children: string | undefined;
  className?: string;
  id?: string;
};

export function BlockTitle({ children, className, id }: BlockTitleProps) {
  if (children === undefined || children === "") {
    return null;
  }
  return (
    <h3 className={cn(BLOCK_TITLE, className)} id={id}>
      <PhraseMarkdown>{children}</PhraseMarkdown>
    </h3>
  );
}
