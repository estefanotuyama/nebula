export function navigate(to: string, state?: unknown): void {
  window.history.pushState(state, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
