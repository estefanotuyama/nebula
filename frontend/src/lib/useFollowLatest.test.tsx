import { act, renderHook } from "@testing-library/react";

import { useFollowLatest } from "./useFollowLatest";

type Pane = {
  scrollHeight: number;
  scrollTop: number;
  clientHeight: number;
  offsetWidth: number;
};

type Box = { top: number; height: number; id?: string };

function stubPane(pane: Pane, blocks: Box[] = []): HTMLElement {
  const element = document.createElement("div");
  Object.defineProperty(element, "scrollHeight", {
    configurable: true,
    get: () => pane.scrollHeight,
  });
  Object.defineProperty(element, "scrollTop", {
    configurable: true,
    get: () => pane.scrollTop,
    set: (value: number) => {
      pane.scrollTop = value;
    },
  });
  Object.defineProperty(element, "clientHeight", {
    configurable: true,
    get: () => pane.clientHeight,
  });
  Object.defineProperty(element, "offsetWidth", {
    configurable: true,
    get: () => pane.offsetWidth,
  });
  for (const box of blocks) {
    const child = document.createElement("div");
    Object.defineProperty(child, "offsetTop", { configurable: true, get: () => box.top });
    Object.defineProperty(child, "offsetHeight", {
      configurable: true,
      get: () => box.height,
    });
    Object.defineProperty(child, "offsetParent", { configurable: true, get: () => element });
    if (box.id !== undefined) {
      child.setAttribute("data-block-id", box.id);
    }
    element.appendChild(child);
  }
  return element;
}

function openPane(pane: Pane, blocks: Box[] = []) {
  const ref = { current: stubPane(pane, blocks) };
  return renderHook(() => useFollowLatest(ref, false));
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

// Pinning a block re-renders the canvas (layout="position") and can spike scrollHeight for one
// frame with nothing new below the fold. A later equal height used to return early and leave
// Jump to latest up. UX.md §7.4: the control exists only while new content landed below.
test("a re-render that does not leave the pane taller announces nothing", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { result, rerender } = openPane(pane);
  expect(result.current.hasNewBelow).toBe(false);

  pane.scrollHeight = 5120;
  rerender();
  pane.scrollHeight = 4897;
  rerender();

  expect(result.current.hasNewBelow).toBe(false);
});

test("a pane that grew, then settled at the new height, still announces it", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { result, rerender } = openPane(pane);

  pane.scrollHeight = 5549;
  rerender();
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

// Measured answering a quiz mid-canvas: scrollHeight grew 42px, width unchanged, and Jump to
// latest rose even though the extra height was the verdict on a block already on screen. 200px
// here is the same class, not a size cutoff: a reveal, a callout, any in-place expansion.
test("a pane that grew above the fold announces nothing", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const above = { top: 120, height: 280 };
  const rest = { top: 400, height: 4497 };
  const { result, rerender } = openPane(pane, [above, rest]);
  expect(result.current.hasNewBelow).toBe(false);

  above.height = 480;
  rest.top = 600;
  pane.scrollHeight = 5097;
  rerender();

  expect(result.current.hasNewBelow).toBe(false);
});

test("a pane that grew below the fold still announces it", () => {
  const pane = { scrollHeight: 4897, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const above = { top: 120, height: 280 };
  const rest = { top: 400, height: 4497 };
  const { result, rerender } = openPane(pane, [above, rest]);

  pane.scrollHeight = 5549;
  rerender();

  expect(result.current.hasNewBelow).toBe(true);
});

test("a reader standing at the bottom is followed onto new content", () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const { rerender } = openPane(pane);

  pane.scrollHeight = 6487;
  rerender();

  expect(pane.scrollTop).toBe(6487);
});

test("a new hold token does not follow the next growth from the bottom", () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const ref = { current: stubPane(pane) };
  const { result, rerender } = renderHook(
    ({ token }: { token: string }) => useFollowLatest(ref, false, token),
    { initialProps: { token: "" } },
  );

  rerender({ token: "event-quiz-1" });
  pane.scrollHeight = 6487;
  rerender({ token: "event-quiz-1" });

  expect(pane.scrollTop).toBe(5029);
  expect(result.current.hasNewBelow).toBe(true);

  act(() => {
    result.current.jumpToLatest();
  });
  pane.scrollHeight = 7200;
  rerender({ token: "event-quiz-1" });

  expect(pane.scrollTop).toBe(7200);
});

// The click and the compose it starts can land in one render (interaction.recorded batched with
// the first canvas.patch). Arming the hold in a finally after that growth has already been
// followed is how follow-latest overrode the post-Check grade.
test("a hold token that arrives with the growth does not follow it", () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const ref = { current: stubPane(pane) };
  const { result, rerender } = renderHook(
    ({ token }: { token: string }) => useFollowLatest(ref, false, token),
    { initialProps: { token: "" } },
  );

  pane.scrollHeight = 6487;
  rerender({ token: "event-quiz-1" });

  expect(pane.scrollTop).toBe(5029);
  expect(result.current.hasNewBelow).toBe(true);
});

// Measured at 1440x900 on "What a transaction actually promises": Check starts below the fold;
// after scrolling it into view, Check grows the card ~60px (scrollTop unchanged) and Jump sat
// on the explanation. The hold is for a later append, not the verdict that armed it.
test("a hold does not announce the in-place growth that armed it", () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const quiz = { top: 5200, height: 400, id: "quiz-1" };
  const ref = { current: stubPane(pane, [quiz]) };
  const { result, rerender } = renderHook(
    ({ token }: { token: string }) => useFollowLatest(ref, false, token),
    { initialProps: { token: "" } },
  );

  quiz.height = 460;
  pane.scrollHeight = 5941;
  rerender({ token: "event-quiz-1" });

  expect(pane.scrollTop).toBe(5029);
  expect(result.current.hasNewBelow).toBe(false);

  const next = document.createElement("div");
  next.setAttribute("data-block-id", "block-2");
  Object.defineProperty(next, "offsetTop", { configurable: true, get: () => 5684 });
  Object.defineProperty(next, "offsetHeight", { configurable: true, get: () => 546 });
  Object.defineProperty(next, "offsetParent", { configurable: true, get: () => ref.current });
  ref.current.appendChild(next);
  pane.scrollHeight = 6487;
  rerender({ token: "event-quiz-1" });

  expect(pane.scrollTop).toBe(5029);
  expect(result.current.hasNewBelow).toBe(true);
});
