import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useReducer,
  useRef,
  useState,
  type RefObject,
} from "react";

// Browser scroll positions can settle fractionally short of the exact maximum.
const BOTTOM_SLACK_PX = 24;
// Heights and offsets round separately while an illustration frame eases through fractional sizes.
const ROUNDING_PX = 1;
const MIN_GLIDE_MS = 320;
const MAX_GLIDE_MS = 600;
// Room above a segment's first block, matching the canvas's own top padding.
const SEGMENT_ROOM_PX = 32;

// Ease-in-out cubic is --motion-glide, cubic-bezier(0.65, 0, 0.35, 1): it never starts at full speed.
const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

/** Glide down to a position; a reader who scrolls mid-glide takes over. */
function glideTo(element: HTMLElement, to: number, frame: { current: number | null }) {
  if (frame.current !== null) {
    cancelAnimationFrame(frame.current);
    frame.current = null;
  }
  if (to <= element.scrollTop) {
    return;
  }
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    element.scrollTop = to;
    return;
  }
  const from = element.scrollTop;
  const duration = Math.min(MIN_GLIDE_MS + (to - from) / 2, MAX_GLIDE_MS);
  let set = from;
  let start: number | null = null;
  const step = (now: number) => {
    if (Math.abs(element.scrollTop - set) > 2) {
      frame.current = null;
      return;
    }
    start ??= now;
    const t = Math.min((now - start) / duration, 1);
    element.scrollTop = from + (to - from) * easeInOutCubic(t);
    set = element.scrollTop;
    frame.current = t < 1 ? requestAnimationFrame(step) : null;
  };
  frame.current = requestAnimationFrame(step);
}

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
    // Static overflow panes may not appear in the offsetParent chain.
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

function lastBlock(pane: HTMLElement): HTMLElement | null {
  const blocks = pane.querySelectorAll("[data-block-id]");
  const last = blocks.item(blocks.length - 1);
  return last instanceof HTMLElement ? last : null;
}

type Segment = { run: string | null; first: HTMLElement };

/** Where a segment is read from: its first block near the top, or the bottom when it is shorter. */
function segmentTop(segment: Segment | null, pane: HTMLElement): number {
  const bottom = pane.scrollHeight - pane.clientHeight;
  return segment === null || !pane.contains(segment.first)
    ? bottom
    : Math.max(0, Math.min(bottom, layoutY(segment.first, pane) - SEGMENT_ROOM_PX));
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
 * Follow appended content only from the bottom, preserving explicit reading positions.
 * With `segmentRun`, children marked `data-segment-block` are read from the start: what one run
 * appends lands with its first block near the top and then grows downward without moving. A run is
 * something the reader asked for, so its segment is followed from anywhere unless they scroll first.
 * While `growsInPlace`, content that outgrows the pane is announced instead of followed.
 */
export function useFollowLatest(
  ref: RefObject<HTMLElement | null>,
  openAtBottom: boolean,
  holdToken = "",
  segmentRun?: string | null,
  growsInPlace = false,
): FollowLatest {
  const [hasNewBelow, setHasNewBelow] = useState(false);
  const measuredHeight = useRef(0);
  const measuredWidth = useRef(0);
  const foldNode = useRef<HTMLElement | null>(null);
  const foldTop = useRef(0);
  const prevHoldToken = useRef(holdToken);
  const holdFollow = useRef(false);
  const lastBlockIdRef = useRef<string | null>(null);
  const lastBlockTop = useRef(0);
  const glideFrame = useRef<number | null>(null);
  const measuredView = useRef(0);
  const segment = useRef<Segment | null>(null);
  const seenSegmentBlocks = useRef<Set<Element> | null>(null);
  const asked = useRef<{ run: string; scrollTop: number } | null>(null);

  useEffect(
    () => () => {
      if (glideFrame.current !== null) {
        cancelAnimationFrame(glideFrame.current);
      }
    },
    [],
  );

  // An illustration frame eases to its drawing's height after the render that caused it.
  const [, remeasure] = useReducer((count: number) => count + 1, 0);
  useEffect(() => {
    const element = ref.current;
    const onTransitionEnd = (event: TransitionEvent) => {
      if (event.propertyName === "padding-bottom") {
        remeasure();
      }
    };
    element?.addEventListener("transitionend", onTransitionEnd);
    return () => element?.removeEventListener("transitionend", onTransitionEnd);
  }, [ref]);

  const jumpToLatest = useCallback(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    // Background tabs may suspend the frames required by smooth scrolling.
    element.scrollTop = segmentTop(segment.current, element);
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

  // A composer that grows takes height from the transcript; a reader at the bottom stays there.
  useEffect(() => {
    const element = ref.current;
    if (element === null || !openAtBottom) {
      return;
    }
    const observer = new ResizeObserver(() => {
      const view = measuredView.current;
      measuredView.current = element.clientHeight;
      if (
        element.clientHeight < view &&
        glideFrame.current === null &&
        element.scrollHeight - element.scrollTop - view <= BOTTOM_SLACK_PX
      ) {
        element.scrollTop = element.scrollHeight;
      }
      measuredHeight.current = element.scrollHeight;
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [openAtBottom, ref]);

  // Any render may change scroll height; equal heights terminate the resulting state render.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useLayoutEffect(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    const height = element.scrollHeight;
    const previous = measuredHeight.current;
    measuredHeight.current = height;
    const view = measuredView.current || element.clientHeight;
    measuredView.current = element.clientHeight;
    // A reader mid-glide is still following, so a burst of appends keeps gliding.
    const atBottom =
      glideFrame.current !== null || previous - element.scrollTop - view <= BOTTOM_SLACK_PX;
    let awaited = false;
    if (typeof segmentRun === "string" && asked.current?.run !== segmentRun) {
      asked.current = { run: segmentRun, scrollTop: element.scrollTop };
      holdFollow.current = false;
    }
    if (segmentRun !== undefined) {
      const nodes = element.querySelectorAll<HTMLElement>("[data-segment-block]");
      const seen = seenSegmentBlocks.current;
      const first = seen === null ? undefined : [...nodes].find((node) => !seen.has(node));
      // Blocks present at load are not a segment that just arrived.
      const current = segment.current;
      // A reader who already read past the segment's start is brought to its next blocks instead.
      const readPast =
        current !== null && atBottom && layoutY(current.first, element) < element.scrollTop;
      if (first !== undefined && (current?.run !== segmentRun || readPast)) {
        awaited =
          asked.current !== null &&
          asked.current.run === segmentRun &&
          current?.run !== segmentRun &&
          asked.current.scrollTop === element.scrollTop;
        segment.current = { run: segmentRun, first };
      }
      seenSegmentBlocks.current = new Set(nodes);
    }
    // offsetWidth distinguishes pane resizing from content-driven scrollbar changes.
    const width = element.offsetWidth;
    const reflowed = width !== measuredWidth.current;
    measuredWidth.current = width;
    const tokenChanged = holdToken !== prevHoldToken.current;
    prevHoldToken.current = holdToken;
    // A token arriving with its append must take effect before the follow decision.
    if (tokenChanged) {
      holdFollow.current = true;
    }
    try {
      // The first non-zero measurement is initial layout, not new content.
      if (previous === 0) {
        if (openAtBottom) {
          element.scrollTop = height;
        }
        return;
      }
      if (height <= previous) {
        // Clear stale announcements after transient layout height decreases.
        if (height < previous) {
          setHasNewBelow(false);
        }
        if (openAtBottom && element.clientHeight < view && glideFrame.current === null && atBottom) {
          element.scrollTop = height;
        }
        return;
      }
      // Growth above an unchanged tail, such as a drawing replacing its placeholder, appended nothing.
      const tail = lastBlock(element);
      if (
        tail !== null &&
        tail.getAttribute("data-block-id") === lastBlockIdRef.current &&
        layoutY(tail, element) - lastBlockTop.current >= height - previous - ROUNDING_PX
      ) {
        return;
      }
      if (growsInPlace && !reflowed) {
        // A glide already bringing the reader to the turn's start still finishes.
        if (glideFrame.current === null && height - element.scrollTop - view > BOTTOM_SLACK_PX) {
          setHasNewBelow(true);
        }
        return;
      }
      if ((atBottom || awaited) && !holdFollow.current) {
        setHasNewBelow(false);
        // Appended content glides into view; a reflow keeps the reader pinned at once.
        if (reflowed) {
          element.scrollTop = height;
        } else {
          glideTo(element, segmentTop(segment.current, element), glideFrame);
        }
        return;
      }
      // The rest of a segment arrives below a reader at its start; it is not news to announce.
      if (
        segment.current !== null &&
        !holdFollow.current &&
        Math.abs(segmentTop(segment.current, element) - element.scrollTop) <= BOTTOM_SLACK_PX
      ) {
        return;
      }
      // Width reflow is not new content and must not trigger the live announcement.
      if (reflowed) {
        return;
      }
      // offsetTop avoids stale FLIP transforms when detecting growth above the fold.
      const anchor = foldNode.current;
      if (anchor !== null && element.contains(anchor)) {
        if (layoutY(anchor, element) - foldTop.current >= height - previous - ROUNDING_PX) {
          return;
        }
      }
      if (holdFollow.current) {
        const tailId = lastBlock(element)?.getAttribute("data-block-id") ?? null;
        // Preserve the hold while the current tail grows in place.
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
      const tail = lastBlock(element);
      lastBlockIdRef.current = tail?.getAttribute("data-block-id") ?? null;
      lastBlockTop.current = tail === null ? 0 : layoutY(tail, element);
    }
  });

  return { hasNewBelow, jumpToLatest, onScroll };
}
