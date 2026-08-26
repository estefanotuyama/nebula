import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { PanelLeft } from "lucide-react";

import {
  deleteStudy,
  deleteTopic,
  getLibrary,
  renameStudy,
  restoreStudy,
  restoreTopic,
} from "@/lib/api";
import { useModalFocus } from "@/lib/useModalFocus";

import { AppShellContext, type AppShellContextValue } from "./appShellContext";
import { Sidebar, type DeleteTarget } from "./Sidebar";

export type AppRoute =
  | { name: "home" }
  | { name: "topic"; topicId: string }
  | { name: "study"; studyId: string };

const COLLAPSE_KEY = "nebula.sidebar.collapsed";

export function AppShell({ route, children }: { route: AppRoute; children: ReactNode }) {
  const isStudy = route.name === "study";
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [overlayOpen, setOverlayOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<DeleteTarget | null>(null);
  const [removed, setRemoved] = useState<DeleteTarget | null>(null);
  const [undoHeld, setUndoHeld] = useState(false);
  const overlayRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();

  const sidebarVisible = isStudy ? overlayOpen : !collapsed;
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary, enabled: sidebarVisible });

  useEffect(() => {
    window.localStorage.setItem(COLLAPSE_KEY, String(collapsed));
  }, [collapsed]);

  useEffect(() => {
    if (!isStudy) {
      setOverlayOpen(false);
    }
  }, [isStudy]);

  useEffect(() => {
    if (!overlayOpen && pendingDelete === null) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      // The confirmation sits above the overlay sidebar, so Escape dismisses the topmost thing only.
      if (pendingDelete !== null) {
        setPendingDelete(null);
        return;
      }
      setOverlayOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [overlayOpen, pendingDelete]);

  const refreshLibrary = useCallback(
    () => queryClient.invalidateQueries({ queryKey: ["library"] }),
    [queryClient],
  );

  const removeItem = useCallback(
    async (target: DeleteTarget) => {
      await (target.kind === "study" ? deleteStudy(target.id) : deleteTopic(target.id));
      await refreshLibrary();
      setUndoHeld(false);
      setRemoved(target);
    },
    [refreshLibrary],
  );

  const renameItem = useCallback(
    async (studyId: string, title: string) => {
      await renameStudy(studyId, title);
      await refreshLibrary();
    },
    [refreshLibrary],
  );

  const confirmDelete = useCallback(async () => {
    if (pendingDelete === null) {
      return;
    }
    setPendingDelete(null);
    await removeItem(pendingDelete);
  }, [pendingDelete, removeItem]);

  const undoRemove = useCallback(async () => {
    if (removed === null) {
      return;
    }
    await (removed.kind === "study" ? restoreStudy(removed.id) : restoreTopic(removed.id));
    await refreshLibrary();
    setRemoved(null);
  }, [removed, refreshLibrary]);

  // The toast takes focus (below), so it must not expire under the learner who is standing on it:
  // that would drop focus on <body> eight seconds after the delete instead of immediately.
  useEffect(() => {
    if (removed === null || undoHeld) {
      return;
    }
    const timer = window.setTimeout(() => setRemoved(null), 8_000);
    return () => window.clearTimeout(timer);
  }, [removed, undoHeld]);

  const contextValue = useMemo<AppShellContextValue>(
    () => ({ openSidebar: () => setOverlayOpen(true) }),
    [],
  );

  useModalFocus(overlayRef, overlayOpen);

  const activeStudyId = route.name === "study" ? route.studyId : null;
  const activeTopicId = route.name === "topic" ? route.topicId : null;

  const renderSidebar = (mode: "docked" | "overlay") => (
    <Sidebar
      activeStudyId={activeStudyId}
      activeTopicId={activeTopicId}
      library={library.data}
      onCollapse={mode === "overlay" ? () => setOverlayOpen(false) : () => setCollapsed(true)}
      onDelete={setPendingDelete}
      onNavigate={mode === "overlay" ? () => setOverlayOpen(false) : undefined}
      onRenameStudy={renameItem}
    />
  );

  return (
    <AppShellContext.Provider value={contextValue}>
      {isStudy ? (
        <div className="h-dvh">
          <Content>{children}</Content>
          {overlayOpen ? (
            <div className="fixed inset-0 z-40">
              {/* The drawer is bg-bg-elev and so is the chat rail behind it, so without a scrim the
                  conversation stayed fully bright underneath, sliced mid-word by the drawer's edge.
                  Same treatment as the delete confirmation. */}
              <div
                aria-hidden="true"
                className="absolute inset-0 bg-bg-deep/70"
                onClick={() => setOverlayOpen(false)}
              />
              <div
                aria-label="Library"
                aria-modal="true"
                className="absolute inset-y-0 left-0 shadow-lg"
                ref={overlayRef}
                role="dialog"
              >
                {renderSidebar("overlay")}
              </div>
            </div>
          ) : null}
        </div>
      ) : collapsed ? (
        <div className="h-dvh">
          <button
            aria-label="Expand sidebar"
            className="fixed left-3 top-3 z-30 flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
            onClick={() => setCollapsed(false)}
            type="button"
          >
            <PanelLeft aria-hidden="true" size={16} />
          </button>
          <Content className="h-dvh overflow-y-auto">{children}</Content>
        </div>
      ) : (
        <div className="flex h-dvh">
          {/* The only layout that walks the library before the page's own content: three stops per
              study, growing with every study, which WCAG 2.4.1 asks for a way past. The overlay and
              collapsed layouts put nothing in front of the content, so neither needs the link. */}
          <SkipToContent />
          {renderSidebar("docked")}
          <Content className="min-w-0 flex-1 overflow-y-auto">{children}</Content>
        </div>
      )}
      {pendingDelete === null ? null : (
        <DeleteConfirmation
          onCancel={() => setPendingDelete(null)}
          onConfirm={() => void confirmDelete()}
          target={pendingDelete}
        />
      )}
      {removed === null ? null : (
        <aside
          aria-live="polite"
          className="fixed bottom-4 right-4 z-50 flex max-w-sm items-center gap-3 rounded-lg border border-edge bg-surface-2 px-4 py-3 text-sm text-fg shadow-lg"
          onBlur={() => setUndoHeld(false)}
          onFocus={() => setUndoHeld(true)}
          onMouseEnter={() => setUndoHeld(true)}
          onMouseLeave={() => setUndoHeld(false)}
        >
          <span className="line-clamp-2">Deleted {removed.label}</span>
          {/* The dialog's opener was the row's own trash icon, which left with the row, so the
              overlay had nothing to hand focus back to. This is where it belongs anyway: delete is
              the one irreversible thing in the product and this is its only recovery, and it was
              the last focusable in the document -- 30+ tab stops away, inside eight seconds. */}
          <button
            autoFocus
            className="font-medium text-fg-muted underline-offset-2 hover:text-fg hover:underline focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            onClick={() => void undoRemove()}
            type="button"
          >
            Undo
          </button>
        </aside>
      )}
    </AppShellContext.Provider>
  );
}

type DeleteConfirmationProps = {
  target: DeleteTarget;
  onCancel: () => void;
  onConfirm: () => void;
};

// Delete is the one irreversible thing in the product: no trash route exists (spec §460 puts one
// out of MVP scope), /library filters deleted rows out, and GET /studies/{id} 404s afterwards, so
// once the undo toast lapses there is no path back. A timer is not a recovery mechanism, so the
// gesture that starts it asks first.
const CONTENT_ID = "page-content";

// Every page renders its own <main> landmark, so this is deliberately a plain div: a second one
// around them would nest landmarks. All a skip target has to be is focusable, which is the tabIndex.
function Content({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={className} id={CONTENT_ID} tabIndex={-1}>
      {children}
    </div>
  );
}

function SkipToContent() {
  return (
    <a
      className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:border focus:border-edge focus:bg-surface-2 focus:px-3 focus:py-2 focus:text-sm focus:text-fg"
      href={`#${CONTENT_ID}`}
    >
      Skip to content
    </a>
  );
}

function DeleteConfirmation({ target, onCancel, onConfirm }: DeleteConfirmationProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  // Cancel is the first focusable, so this is also the autofocus UX.md 2.1 asks for.
  useModalFocus(dialogRef, true);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div aria-hidden="true" className="absolute inset-0 bg-bg-deep/70" onClick={onCancel} />
      <div
        aria-labelledby={titleId}
        aria-modal="true"
        className="relative w-full max-w-sm rounded-xl border border-edge bg-bg-elev p-5 shadow-lg"
        ref={dialogRef}
        role="dialog"
      >
        <h2 className="text-sm font-medium text-fg" id={titleId}>
          Delete this {target.kind}?
        </h2>
        <p className="mt-2 text-[13px] text-fg-muted">
          {target.label} leaves your library, and undo is only offered for a few seconds after.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <button
            className="rounded-md border border-edge px-3 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            onClick={onCancel}
            type="button"
          >
            Cancel
          </button>
          <button
            className="rounded-md px-3 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-warning focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            onClick={onConfirm}
            type="button"
          >
            Delete
          </button>
        </div>
      </div>
    </div>
  );
}

function readCollapsed(): boolean {
  return window.localStorage.getItem(COLLAPSE_KEY) === "true";
}
