import { PhraseMarkdown } from "@/components/Markdown";
import { cn } from "@/lib/utils";

// Canvas typography follows semantic role rather than block type.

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
