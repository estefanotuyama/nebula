import '@testing-library/jest-dom'

// React Flow requires ResizeObserver which jsdom doesn't provide
if (!global.ResizeObserver) {
  global.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
}
