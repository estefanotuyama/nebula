import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { PanelLeft } from "lucide-react";

import { deleteStudy, deleteTopic, getLibrary, restoreStudy, restoreTopic } from "@/lib/api";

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
  const [removed, setRemoved] = useState<DeleteTarget | null>(null);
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
    if (!overlayOpen) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOverlayOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [overlayOpen]);

  const refreshLibrary = useCallback(
    () => queryClient.invalidateQueries({ queryKey: ["library"] }),
    [queryClient],
  );

  const removeItem = useCallback(
    async (target: DeleteTarget) => {
      await (target.kind === "study" ? deleteStudy(target.id) : deleteTopic(target.id));
      await refreshLibrary();
      setRemoved(target);
    },
    [refreshLibrary],
  );

  const undoRemove = useCallback(async () => {
    if (removed === null) {
      return;
    }
    await (removed.kind === "study" ? restoreStudy(removed.id) : restoreTopic(removed.id));
    await refreshLibrary();
    setRemoved(null);
  }, [removed, refreshLibrary]);

  useEffect(() => {
    if (removed === null) {
      return;
    }
    const timer = window.setTimeout(() => setRemoved(null), 8_000);
    return () => window.clearTimeout(timer);
  }, [removed]);

  const contextValue = useMemo<AppShellContextValue>(
    () => ({ openSidebar: () => setOverlayOpen(true) }),
    [],
  );

  const activeStudyId = route.name === "study" ? route.studyId : null;
  const activeTopicId = route.name === "topic" ? route.topicId : null;

  const renderSidebar = (mode: "docked" | "overlay") => (
    <Sidebar
      activeStudyId={activeStudyId}
      activeTopicId={activeTopicId}
      library={library.data}
      onCollapse={mode === "overlay" ? () => setOverlayOpen(false) : () => setCollapsed(true)}
      onDelete={(target) => void removeItem(target)}
      onNavigate={mode === "overlay" ? () => setOverlayOpen(false) : undefined}
    />
  );

  return (
    <AppShellContext.Provider value={contextValue}>
      {isStudy ? (
        <div className="h-dvh">
          {children}
          {overlayOpen ? (
            <div className="fixed inset-0 z-40">
              <div aria-hidden="true" className="absolute inset-0" onClick={() => setOverlayOpen(false)} />
              <div className="absolute inset-y-0 left-0 shadow-lg">{renderSidebar("overlay")}</div>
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
          <div className="h-dvh overflow-y-auto">{children}</div>
        </div>
      ) : (
        <div className="flex h-dvh">
          {renderSidebar("docked")}
          <div className="min-w-0 flex-1 overflow-y-auto">{children}</div>
        </div>
      )}
      {removed === null ? null : (
        <aside
          aria-live="polite"
          className="fixed bottom-4 right-4 z-50 flex max-w-sm items-center gap-3 rounded-lg border border-edge bg-surface-2 px-4 py-3 text-sm text-fg shadow-lg"
        >
          <span className="line-clamp-2">Deleted {removed.label}</span>
          <button
            className="font-medium text-fg-muted underline-offset-2 hover:text-fg hover:underline"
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

function readCollapsed(): boolean {
  return window.localStorage.getItem(COLLAPSE_KEY) === "true";
}
