import { act, renderHook, waitFor } from "@testing-library/react";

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

test("a reader standing at the bottom is followed onto new content", async () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const { rerender } = openPane(pane);

  pane.scrollHeight = 6487;
  rerender();

  await waitFor(() => expect(pane.scrollTop).toBe(5635));
});

test("an append that lands mid-glide is followed too", async () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const { result, rerender } = openPane(pane);

  pane.scrollHeight = 6487;
  rerender();
  await waitFor(() => expect(pane.scrollTop).toBeGreaterThan(5029));
  pane.scrollHeight = 7200;
  rerender();

  await waitFor(() => expect(pane.scrollTop).toBe(6348));
  expect(result.current.hasNewBelow).toBe(false);
});

test("a reader who scrolls mid-glide takes over", async () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const { rerender } = openPane(pane);

  pane.scrollHeight = 6487;
  rerender();
  await waitFor(() => expect(pane.scrollTop).toBeGreaterThan(5029));
  pane.scrollTop = 1000;
  await new Promise((resolve) => setTimeout(resolve, 600));

  expect(pane.scrollTop).toBe(1000);
});

test("a new hold token does not follow the next growth from the bottom", async () => {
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

  await waitFor(() => expect(pane.scrollTop).toBe(6348));
});

test("a render while a frame above the tail is still easing does not follow it", async () => {
  const pane = { scrollHeight: 1300, scrollTop: 600, clientHeight: 700, offsetWidth: 995 };
  const callout = { top: 1000, height: 300, id: "callout" };
  const ref = { current: stubPane(pane, [callout]) };
  const { rerender } = renderHook(() => useFollowLatest(ref, false));

  // 4.5px of growth: the scroll height rounds up and the tail's offset rounds down.
  pane.scrollHeight = 1305;
  callout.top = 1004;
  rerender();
  await new Promise((resolve) => setTimeout(resolve, 400));

  expect(pane.scrollTop).toBe(600);
});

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

test("a frame that finishes easing to its drawing's height is followed from the bottom", async () => {
  const pane = { scrollHeight: 5881, scrollTop: 5029, clientHeight: 852, offsetWidth: 995 };
  const ref = { current: stubPane(pane) };
  renderHook(() => useFollowLatest(ref, false));

  pane.scrollHeight = 5980;
  const settled = Object.assign(new Event("transitionend", { bubbles: true }), {
    propertyName: "padding-bottom",
  });
  act(() => {
    ref.current.dispatchEvent(settled);
  });

  await waitFor(() => expect(pane.scrollTop).toBe(5128));
});

test("a drawing landing above the tail is neither followed nor announced", () => {
  const pane = { scrollHeight: 1300, scrollTop: 600, clientHeight: 700, offsetWidth: 995 };
  const formula = { top: 500, height: 300, id: "formula" };
  const callout = { top: 1000, height: 300, id: "callout" };
  const ref = { current: stubPane(pane, [formula, callout]) };
  const { result, rerender } = renderHook(() => useFollowLatest(ref, false));

  const drawing = document.createElement("div");
  drawing.setAttribute("data-block-id", "drawing");
  Object.defineProperty(drawing, "offsetTop", { configurable: true, get: () => 820 });
  Object.defineProperty(drawing, "offsetHeight", { configurable: true, get: () => 450 });
  Object.defineProperty(drawing, "offsetParent", { configurable: true, get: () => ref.current });
  ref.current.insertBefore(drawing, ref.current.lastChild);
  callout.top = 1290;
  pane.scrollHeight = 1590;
  rerender();

  expect(pane.scrollTop).toBe(600);
  expect(result.current.hasNewBelow).toBe(false);
});

function segmentPane(pane: Pane) {
  const element = stubPane(pane);
  const append = (top: number) => {
    const node = document.createElement("div");
    node.setAttribute("data-segment-block", "");
    Object.defineProperty(node, "offsetTop", { configurable: true, get: () => top });
    Object.defineProperty(node, "offsetParent", { configurable: true, get: () => element });
    element.appendChild(node);
  };
  return { ref: { current: element }, append };
}

test("a segment taller than the pane is read from its first block, not its end", async () => {
  const pane = { scrollHeight: 1300, scrollTop: 600, clientHeight: 700, offsetWidth: 995 };
  const { ref, append } = segmentPane(pane);
  append(32);
  const { result, rerender } = renderHook(() => useFollowLatest(ref, false, "", "run-1"));

  append(1332);
  pane.scrollHeight = 2600;
  rerender();

  await waitFor(() => expect(pane.scrollTop).toBe(1300));
  expect(result.current.hasNewBelow).toBe(false);
});

test("the rest of a run's segment grows below without moving or alerting its reader", async () => {
  const pane = { scrollHeight: 700, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { ref, append } = segmentPane(pane);
  const { result, rerender } = renderHook(() => useFollowLatest(ref, false, "", "run-1"));

  append(32);
  pane.scrollHeight = 900;
  rerender();
  append(870);
  pane.scrollHeight = 1700;
  rerender();
  await new Promise((resolve) => setTimeout(resolve, 400));

  expect(pane.scrollTop).toBe(0);
  expect(result.current.hasNewBelow).toBe(false);
});

test("a transcript at its latest line stays there when the composer grows", () => {
  let resized = () => undefined as void;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback: () => void) {
        resized = callback;
      }
      observe() {}
      disconnect() {}
    },
  );
  try {
    const pane = { scrollHeight: 2000, scrollTop: 1300, clientHeight: 700, offsetWidth: 400 };
    const ref = { current: stubPane(pane) };
    renderHook(() => useFollowLatest(ref, true));
    pane.scrollTop = 1300;

    pane.clientHeight = 620;
    act(() => resized());

    expect(pane.scrollTop).toBeGreaterThanOrEqual(1380);
  } finally {
    vi.unstubAllGlobals();
  }
});

test("a run's segment is brought into view from anywhere, unless the reader scrolls first", async () => {
  const pane = { scrollHeight: 2000, scrollTop: 0, clientHeight: 700, offsetWidth: 995 };
  const { ref, append } = segmentPane(pane);
  append(32);
  const { result, rerender } = renderHook(
    ({ run }: { run: string | null }) => useFollowLatest(ref, false, "", run),
    { initialProps: { run: null as string | null } },
  );

  rerender({ run: "run-1" });
  append(2024);
  pane.scrollHeight = 3400;
  rerender({ run: "run-1" });
  await waitFor(() => expect(pane.scrollTop).toBe(1992));

  pane.scrollTop = 400;
  rerender({ run: "run-2" });
  pane.scrollTop = 600;
  append(3424);
  pane.scrollHeight = 4800;
  rerender({ run: "run-2" });
  await new Promise((resolve) => setTimeout(resolve, 700));

  expect(pane.scrollTop).toBe(600);
  expect(result.current.hasNewBelow).toBe(true);
});

test("an answer that outgrows its room is announced, never scrolled under its reader", () => {
  const pane = { scrollHeight: 1200, scrollTop: 500, clientHeight: 700, offsetWidth: 350 };
  const ref = { current: stubPane(pane) };
  const { result, rerender } = renderHook(() => useFollowLatest(ref, false, "", undefined, true));

  pane.scrollHeight = 1300;
  rerender();

  expect(pane.scrollTop).toBe(500);
  expect(result.current.hasNewBelow).toBe(true);
});
