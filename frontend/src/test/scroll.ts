/**
 * Give one element a scroll geometry the test controls.
 *
 * jsdom does no layout, so every dimension the follow logic reads measures zero and its `scrollTop`
 * setter is a no-op. The returned object is the geometry itself: write `height` to grow the pane,
 * read `top` to see where the pane ended up. Writes through the element clamp the way a browser's
 * do, so an over-scroll lands on the real maximum rather than the number that was assigned.
 */
export type StubbedScroller = { height: number; top: number };

export function stubScroller(
  element: HTMLElement,
  clientHeight: number,
  scrollHeight: number,
): StubbedScroller {
  const geometry: StubbedScroller = { height: scrollHeight, top: 0 };
  Object.defineProperty(element, "clientHeight", { configurable: true, get: () => clientHeight });
  Object.defineProperty(element, "scrollHeight", { configurable: true, get: () => geometry.height });
  Object.defineProperty(element, "scrollTop", {
    configurable: true,
    get: () => geometry.top,
    set: (value: number) => {
      geometry.top = Math.max(0, Math.min(value, geometry.height - clientHeight));
    },
  });
  return geometry;
}
