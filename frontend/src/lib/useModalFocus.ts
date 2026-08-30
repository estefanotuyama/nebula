import { useEffect, type RefObject } from "react";

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(",");

/** Trap focus in an open overlay and restore its connected opener. */
export function useModalFocus(container: RefObject<HTMLElement | null>, open: boolean): void {
  useEffect(() => {
    const element = container.current;
    if (!open || element === null) {
      return;
    }
    const opener = document.activeElement;
    focusables(element)[0]?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      const active = document.activeElement;
      // A nested overlay owns focus while the active element is outside this container.
      if (event.key !== "Tab" || active === null || !element.contains(active)) {
        return;
      }
      const stops = focusables(element);
      const edge = event.shiftKey ? stops[0] : stops[stops.length - 1];
      if (active !== edge) {
        return;
      }
      event.preventDefault();
      (event.shiftKey ? stops[stops.length - 1] : stops[0])?.focus();
    };

    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      // Detached openers cannot receive focus; the caller must provide another destination.
      if (opener instanceof HTMLElement && opener.isConnected) {
        opener.focus();
      }
    };
  }, [container, open]);
}

function focusables(element: HTMLElement): HTMLElement[] {
  return [...element.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((node) => node.tabIndex >= 0);
}
