import '@testing-library/jest-dom'

// React Flow requires ResizeObserver which jsdom doesn't provide
if (!global.ResizeObserver) {
  global.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
}

// Framer Motion's useInView requires IntersectionObserver which jsdom doesn't provide
if (!global.IntersectionObserver) {
  global.IntersectionObserver = class {
    readonly root = null
    readonly rootMargin = '0px'
    readonly thresholds: ReadonlyArray<number> = [0]
    constructor(private callback: IntersectionObserverCallback) {}
    observe(target: Element) {
      // Immediately report as intersecting so animations resolve in tests
      this.callback(
        [{ target, isIntersecting: true, intersectionRatio: 1 } as IntersectionObserverEntry],
        this as unknown as IntersectionObserver,
      )
    }
    unobserve() {}
    disconnect() {}
    takeRecords(): IntersectionObserverEntry[] { return [] }
  } as unknown as typeof IntersectionObserver
}
