import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from "react";

// "At the bottom" is a band, not an equality: a pane scrolled to its own end lands a fraction short
// of its maximum (measured 0.5px at 1280x800), and a learner one part-line above it is still reading
// the end. One line of chat prose is the tolerance.
const BOTTOM_SLACK_PX = 24;

export type FollowLatest = {
  hasNewBelow: boolean;
  onScroll: () => void;
  jumpToLatest: () => void;
};

/**
 * Watch a scrolling pane for content that lands below its fold.
 *
 * `follow` is the whole difference between the study screen's two panes (UX.md §7.3 / §7.4): a
 * transcript whose end the learner is already reading stays at the end, while a lesson is a
 * document and never moves under its reader. Both report growth past the fold, so neither pane can
 * grow off screen with nothing saying so.
 *
 * Nobody who scrolled up is ever moved. The decision is made from the height the pane had *before*
 * this render, which against an unchanged `scrollTop` says exactly where the learner was standing
 * when the content arrived.
 */
export function useFollowLatest(ref: RefObject<HTMLElement | null>, follow: boolean): FollowLatest {
  const [hasNewBelow, setHasNewBelow] = useState(false);
  const measuredHeight = useRef(0);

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
  // chain, because the render that follows measures the same height and leaves at `height <=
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
    // A pane that measured zero was not laid out yet, so its first real measurement is the pane
    // opening rather than growing: a transcript opens on its latest turn, a document at its top,
    // and neither is news.
    if (previous === 0) {
      if (follow) {
        element.scrollTop = height;
      }
      return;
    }
    if (height <= previous) {
      return;
    }
    if (follow && previous - element.scrollTop - element.clientHeight <= BOTTOM_SLACK_PX) {
      element.scrollTop = height;
      return;
    }
    if (height - element.clientHeight > BOTTOM_SLACK_PX) {
      setHasNewBelow(true);
    }
  });

  return { hasNewBelow, jumpToLatest, onScroll };
}
