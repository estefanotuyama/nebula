/** Stub browser-style scroll geometry and clamping in jsdom. */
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
