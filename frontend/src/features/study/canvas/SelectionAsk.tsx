import { useCallback, useEffect, useState, type RefObject } from "react";
import { X } from "lucide-react";

import { NebulaMark } from "@/components/NebulaMark";

type Anchor = { blockId: string; left: number; top: number };

const PILL_HALF_WIDTH_PX = 84;

// Selecting text inside one block offers to ask about that block; nothing appears on hover.
export function SelectionAsk({
  paneRef,
  onAsk,
}: {
  paneRef: RefObject<HTMLElement | null>;
  onAsk: (blockId: string) => void;
}) {
  const [anchor, setAnchor] = useState<Anchor | null>(null);

  const locate = useCallback(() => {
    setAnchor(selectionAnchor(paneRef.current));
  }, [paneRef]);

  useEffect(() => {
    const pane = paneRef.current;
    const dismiss = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAnchor(null);
      }
    };
    document.addEventListener("selectionchange", locate);
    document.addEventListener("keydown", dismiss);
    pane?.addEventListener("scroll", locate);
    return () => {
      document.removeEventListener("selectionchange", locate);
      document.removeEventListener("keydown", dismiss);
      pane?.removeEventListener("scroll", locate);
    };
  }, [locate, paneRef]);

  if (anchor === null) {
    return null;
  }
  const close = () => {
    window.getSelection()?.removeAllRanges();
    setAnchor(null);
  };
  return (
    // Buttons keep the selection alive until their click lands.
    <div
      className="motion-jump-in absolute z-10 flex h-8 -translate-x-1/2 -translate-y-full items-center rounded-full bg-fg text-[13px] font-medium text-bg-deep shadow-lg"
      onMouseDown={(event) => event.preventDefault()}
      style={{ left: anchor.left, top: anchor.top }}
    >
      <button
        className="flex h-full items-center gap-2 rounded-l-full pl-3 pr-2.5 transition-colors hover:bg-brand-strong focus-visible:-outline-offset-2 focus-visible:outline-bg-deep"
        onClick={() => {
          onAsk(anchor.blockId);
          close();
        }}
        type="button"
      >
        <NebulaMark size={14} />
        Ask about this
      </button>
      <span aria-hidden="true" className="h-4 w-px bg-bg-deep/20" />
      <button
        aria-label="Dismiss"
        className="flex h-full items-center rounded-r-full pl-2 pr-2.5 transition-colors hover:bg-brand-strong focus-visible:-outline-offset-2 focus-visible:outline-bg-deep"
        onClick={close}
        type="button"
      >
        <X aria-hidden="true" size={14} />
      </button>
    </div>
  );
}

function selectionAnchor(pane: HTMLElement | null): Anchor | null {
  const selection = window.getSelection();
  const frame = pane?.parentElement;
  if (
    pane == null ||
    frame == null ||
    selection === null ||
    selection.isCollapsed ||
    selection.rangeCount === 0
  ) {
    return null;
  }
  if (selection.toString().trim().length < 2) {
    return null;
  }
  const range = selection.getRangeAt(0);
  const block = blockOf(range.startContainer);
  if (
    block === null ||
    block !== blockOf(range.endContainer) ||
    !pane.contains(block)
  ) {
    return null;
  }
  const box = range.getBoundingClientRect();
  const frameBox = frame.getBoundingClientRect();
  const centre = box.left + box.width / 2 - frameBox.left;
  return {
    blockId: block.dataset.blockId ?? "",
    left: Math.min(
      Math.max(centre, PILL_HALF_WIDTH_PX),
      frameBox.width - PILL_HALF_WIDTH_PX,
    ),
    top: Math.max(box.top - frameBox.top - 8, 40),
  };
}

function blockOf(node: Node): HTMLElement | null {
  const element = node instanceof HTMLElement ? node : node.parentElement;
  return element?.closest<HTMLElement>("[data-block-id]") ?? null;
}
