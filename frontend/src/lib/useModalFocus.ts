import { useEffect, type RefObject } from "react";

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(",");

/**
 * Keep the keyboard inside an open overlay, and hand focus back to whatever opened it.
 *
 * An overlay that covers the page but leaves the tab order alone is worse than no overlay: measured
 * on a 34-block study, the sidebar drawer's own first item was tab stop 54, so reaching the library
 * meant walking every control the drawer was covering. Escape closing is handled by the caller.
 */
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
      // A second overlay above this one owns the focus; wrapping it back here would fight it.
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
      // An opener that unmounted with the thing it opened -- the delete confirmation's own trash
      // icon leaves with its row -- cannot take focus back: .focus() on a detached node is a silent
      // no-op that drops the learner on <body>. Restoring is the overlay's job only while the
      // opener still exists; where it does not, the caller owes focus a destination of its own.
      if (opener instanceof HTMLElement && opener.isConnected) {
        opener.focus();
      }
    };
  }, [container, open]);
}

function focusables(element: HTMLElement): HTMLElement[] {
  // `button` matches every enabled button, including those taken off the highway with tabindex=-1.
  return [...element.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((node) => node.tabIndex >= 0);
}
