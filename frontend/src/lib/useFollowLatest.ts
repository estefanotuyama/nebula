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

// Ease-in-out cubic is --motion-glide, cubic-bezier(0.65, 0, 0.35, 1): it never starts at full speed.
const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

/** Glide to the bottom as it stands now; a reader who scrolls mid-glide takes over. */
function glideToBottom(element: HTMLElement, frame: { current: number | null }) {
  if (frame.current !== null) {
    cancelAnimationFrame(frame.current);
    frame.current = null;
  }
  const to = element.scrollHeight - element.clientHeight;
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

/** Follow appended content only from the bottom, preserving explicit reading positions. */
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
  const lastBlockTop = useRef(0);
  const glideFrame = useRef<number | null>(null);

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
      // A reader mid-glide is still following, so a burst of appends keeps gliding.
      const atBottom =
        glideFrame.current !== null ||
        previous - element.scrollTop - element.clientHeight <= BOTTOM_SLACK_PX;
      if (atBottom && !holdFollow.current) {
        // Appended content glides into view; a reflow keeps the reader pinned at once.
        if (reflowed) {
          element.scrollTop = height;
        } else {
          glideToBottom(element, glideFrame);
        }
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
