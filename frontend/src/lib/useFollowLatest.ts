import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from "react";

// "At the bottom" is a band, not an equality: a pane scrolled to its own end lands a fraction short
// of its maximum (measured 0.5px at 1280x800), and a learner one part-line above it is still reading
// the end. One line of chat prose is the tolerance.
const BOTTOM_SLACK_PX = 24;

function layoutY(node: HTMLElement, pane: HTMLElement): number {
  let y = 0;
  let current: HTMLElement | null = node;
  while (current !== null && current !== pane) {
    y += current.offsetTop;
    const parent: Element | null = current.offsetParent;
    if (!(parent instanceof HTMLElement)) {
      return y;
    }
    if (parent === pane) {
      return y;
    }
    // Static overflow panes are not offsetParent, so the chain jumps to a positioned ancestor
    // outside the pane; subtract the pane's offset to that same ancestor.
    if (!pane.contains(parent)) {
      let paneY = 0;
      let ancestor: HTMLElement | null = pane;
      while (ancestor !== null && ancestor !== parent) {
        paneY += ancestor.offsetTop;
        const next: Element | null = ancestor.offsetParent;
        ancestor = next instanceof HTMLElement ? next : null;
      }
      return y - paneY;
    }
    current = parent;
  }
  return y;
}

function lastBlockId(pane: HTMLElement): string | null {
  const blocks = pane.querySelectorAll("[data-block-id]");
  const last = blocks.item(blocks.length - 1);
  return last instanceof HTMLElement ? last.getAttribute("data-block-id") : null;
}

function nodeAtFold(pane: HTMLElement): HTMLElement | null {
  const fold = pane.scrollTop + pane.clientHeight;
  let found: HTMLElement | null = null;
  const visit = (node: HTMLElement) => {
    const top = layoutY(node, pane);
    if (top < fold && top + node.offsetHeight >= fold) {
      found = node;
      for (const child of node.children) {
        if (child instanceof HTMLElement) {
          visit(child);
        }
      }
    }
  };
  for (const child of pane.children) {
    if (child instanceof HTMLElement) {
      visit(child);
    }
  }
  return found;
}

export type FollowLatest = {
  hasNewBelow: boolean;
  onScroll: () => void;
  jumpToLatest: () => void;
};

/**
 * Watch a scrolling pane for content that lands below its fold.
 *
 * Both panes follow from their own bottom edge and neither follows from anywhere else: a reader
 * standing at the end of a pane has no reading position to protect, and one who scrolled up has all
 * of it (UX.md §7.3 / §7.4). Whoever is not at the bottom is handed **Jump to latest** instead, so
 * neither pane can grow off screen with nothing saying so.
 *
 * `openAtBottom` is the whole difference between the two: the rail is a transcript, so it opens on
 * its latest turn; the canvas is a document, so it opens at the beginning.
 *
 * `holdToken` is the canvas's exception: a new value means the learner just established a reading
 * position (an in-view quiz answer) even at the bottom, so the next append is announced rather than
 * followed. The in-place verdict that armed it is not that append. The rail never passes one.
 *
 * Nobody who scrolled up is ever moved. The decision is made from the height the pane had *before*
 * this render, which against an unchanged `scrollTop` says exactly where the learner was standing
 * when the content arrived.
 */
export function useFollowLatest(
  ref: RefObject<HTMLElement | null>,
  openAtBottom: boolean,
  holdToken = "",
): FollowLatest {
  const [hasNewBelow, setHasNewBelow] = useState(false);
  const measuredHeight = useRef(0);
  const measuredWidth = useRef(0);
  const foldNode = useRef<HTMLElement | null>(null);
  const foldTop = useRef(0);
  const prevHoldToken = useRef(holdToken);
  const holdFollow = useRef(false);
  const lastBlockIdRef = useRef<string | null>(null);

  const jumpToLatest = useCallback(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    // Assigned, never animated: a smooth scroll gates the arrival of the thing the learner just
    // asked for on animation frames a backgrounded tab never runs.
    element.scrollTop = element.scrollHeight;
    setHasNewBelow(false);
  }, [ref]);

  const onScroll = useCallback(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    if (element.scrollHeight - element.scrollTop - element.clientHeight <= BOTTOM_SLACK_PX) {
      setHasNewBelow(false);
    }
  }, [ref]);

  // Deliberately every render: any render is one that may have changed the pane's height, and there
  // is no cheaper signature for "the content grew" than the height itself. The state it sets cannot
  // chain, because the render that follows measures the same height and leaves at `height ===
  // previous`.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useLayoutEffect(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    const height = element.scrollHeight;
    const previous = measuredHeight.current;
    measuredHeight.current = height;
    // Border box, not content box: a scrollbar appearing narrows clientWidth, and that happens
    // *because* content arrived, which is news. Only the pane's own width changing is not.
    const width = element.offsetWidth;
    const reflowed = width !== measuredWidth.current;
    measuredWidth.current = width;
    const tokenChanged = holdToken !== prevHoldToken.current;
    prevHoldToken.current = holdToken;
    // Arm before the follow decision. A token that arrives on the same render as the
    // compose it is holding must already be in force, or that growth follows.
    if (tokenChanged) {
      holdFollow.current = true;
    }
    try {
      // A pane that measured zero was not laid out yet, so its first real measurement is the pane
      // opening rather than growing: a transcript opens on its latest turn, a document at its top,
      // and neither is news.
      if (previous === 0) {
        if (openAtBottom) {
          element.scrollTop = height;
        }
        return;
      }
      if (height <= previous) {
        // Pinning re-renders the canvas (layout="position") and can spike scrollHeight for one
        // frame with nothing new below the fold. Returning here used to leave Jump to latest up
        // after the pane settled (UX.md §7.4).
        if (height < previous) {
          setHasNewBelow(false);
        }
        return;
      }
      const atBottom = previous - element.scrollTop - element.clientHeight <= BOTTOM_SLACK_PX;
      if (atBottom && !holdFollow.current) {
        element.scrollTop = height;
        return;
      }
      // A narrower pane reflows its prose into more lines, so scrollHeight grows with nothing having
      // arrived. The height test alone cannot tell that from a message landing, and the control it
      // raises sits in an aria-live region -- so dragging the rail told a screen-reader user that
      // content arrived. A reader already at the bottom is still carried, above: staying at the end
      // through a resize is not an announcement.
      if (reflowed) {
        return;
      }
      // In-place growth above the fold is not content landing below it: a quiz verdict, a reveal,
      // a callout expanding. The node that sat on the fold moves down by the whole delta iff every
      // new pixel was above it. offsetTop, not getBoundingClientRect: canvas blocks use
      // layout="position", whose FLIP transform runs in a child useLayoutEffect and would still
      // report the old visual top. Do not consume a hold here: the verdict that armed it is this
      // class of growth, and the append it is holding is still ahead.
      const anchor = foldNode.current;
      if (anchor !== null && element.contains(anchor)) {
        if (layoutY(anchor, element) - foldTop.current >= height - previous) {
          return;
        }
      }
      if (holdFollow.current) {
        const tailId = lastBlockId(element);
        // Same last block: the verdict grew in place, including at the fold where the form
        // unmounts and the above-fold anchor check cannot fire. A new last block is the append
        // the hold is for (UX.md §7.4).
        if (tailId !== null && tailId === lastBlockIdRef.current) {
          return;
        }
        holdFollow.current = false;
      }
      if (height - element.clientHeight > BOTTOM_SLACK_PX) {
        setHasNewBelow(true);
      }
    } finally {
      const node = nodeAtFold(element);
      foldNode.current = node;
      foldTop.current = node === null ? 0 : layoutY(node, element);
      lastBlockIdRef.current = lastBlockId(element);
    }
  });

  return { hasNewBelow, jumpToLatest, onScroll };
}
