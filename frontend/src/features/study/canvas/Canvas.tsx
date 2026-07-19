import { BlockRenderer } from "./BlockRenderer";
import type { CanvasBlock } from "../types";

type CanvasProps = {
  blocks: CanvasBlock[];
};

export function Canvas({ blocks }: CanvasProps) {
  return (
    <section aria-label="Lesson canvas" className="space-y-6 px-6 py-8 lg:px-10">
      {blocks.map((block) => (
        <BlockRenderer block={block} key={block.id} />
      ))}
    </section>
  );
}
