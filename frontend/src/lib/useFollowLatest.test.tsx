import { renderHook } from "@testing-library/react";

import { useFollowLatest } from "./useFollowLatest";

type Pane = {
  scrollHeight: number;
  scrollTop: number;
  clientHeight: number;
  offsetWidth: number;
};

// jsdom lays nothing out, so the pane is the four numbers the hook actually reads.
function openPane(pane: Pane) {
  const ref = { current: pane as unknown as HTMLElement };
  const view = renderHook(() => useFollowLatest(ref, false));
  return view;
}

test("a pane that grew only because it was narrowed announces nothing", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { result, rerender } = openPane(pane);
  expect(result.current.hasNewBelow).toBe(false);

  // The rail splitter moves 15 steps: the canvas narrows, its prose reflows into more lines, and
  // scrollHeight grows with nothing having arrived. The pill's wrapper is aria-live, so showing it
  // here tells a screen-reader user that content landed when none did.
  pane.offsetWidth = 972;
  pane.scrollHeight = 4920;
  rerender();

  expect(result.current.hasNewBelow).toBe(false);
});

test("a pane that grew at its own width announces it", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { result, rerender } = openPane(pane);

  pane.scrollHeight = 5549;
  rerender();

  expect(result.current.hasNewBelow).toBe(true);
});

test("a reader standing at the bottom stays there through a resize", () => {
  const pane = { scrollHeight: 4897, scrollTop: 4197, clientHeight: 700, offsetWidth: 995 };
  const { rerender } = openPane(pane);

  pane.offsetWidth = 972;
  pane.scrollHeight = 4920;
  rerender();

  expect(pane.scrollTop).toBe(4920);
});
