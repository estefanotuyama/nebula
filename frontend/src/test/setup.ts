import "@testing-library/jest-dom/vitest";

import { transferableAbortController } from "node:util";
import { afterAll, afterEach, beforeAll } from "vitest";

import { server } from "./server";

try {
  new Request("http://localhost", { signal: new AbortController().signal });
} catch {
  Object.defineProperty(globalThis, "AbortController", {
    configurable: true,
    value: transferableAbortController().constructor,
  });
}

if (globalThis.localStorage === undefined) {
  const values = new Map<string, string>();
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      clear: () => values.clear(),
      getItem: (key: string) => values.get(key) ?? null,
      key: (index: number) => [...values.keys()][index] ?? null,
      get length() {
        return values.size;
      },
      removeItem: (key: string) => values.delete(key),
      setItem: (key: string, value: string) => values.set(key, value),
    } satisfies Storage,
  });
}

if (typeof window !== "undefined" && window.matchMedia === undefined) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

if (globalThis.ResizeObserver === undefined) {
  globalThis.ResizeObserver = class ResizeObserverStub {
    observe(): void {
      return;
    }

    unobserve(): void {
      return;
    }

    disconnect(): void {
      return;
    }
  } as unknown as typeof ResizeObserver;
}

beforeAll(async () => {
  const request = new Request("http://localhost", {
    body: "message=test",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    method: "POST",
  });
  const nativeFormData = await request.formData();
  if (!(new FormData() instanceof nativeFormData.constructor)) {
    globalThis.FormData = nativeFormData.constructor as typeof FormData;
  }
  server.listen({ onUnhandledRequest: "error" });
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
