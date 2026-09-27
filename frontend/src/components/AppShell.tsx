import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { PanelLeft } from "lucide-react";

import {
  deleteStudy,
  deleteTopic,
  getLibrary,
  renameStudy,
} from "@/lib/api";
import { useModalFocus } from "@/lib/useModalFocus";

import { AppShellContext, type AppShellContextValue } from "./appShellContext";
import { Sidebar, type DeleteTarget } from "./Sidebar";

export type AppRoute =
  | { name: "home" }
  | { name: "topic"; topicId: string }
  | { name: "study"; studyId: string };

const COLLAPSE_KEY = "nebula.sidebar.collapsed";
// framer-motion takes easing as numbers; these match --motion-enter and --motion-exit.
const ENTER_EASE = [0.22, 1, 0.36, 1] as const;
const EXIT_EASE = [0.4, 0, 1, 1] as const;

export function AppShell({ route, children }: { route: AppRoute; children: ReactNode }) {
  const isStudy = route.name === "study";
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [overlayOpen, setOverlayOpen] = useState(false);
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
    if (!overlayOpen) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      setOverlayOpen(false);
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
      onDelete={removeItem}
      onNavigate={mode === "overlay" ? () => setOverlayOpen(false) : undefined}
      onRenameStudy={renameItem}
    />
  );

  return (
    <AppShellContext.Provider value={contextValue}>
      {isStudy ? (
        <div className="h-dvh">
          <Content>{children}</Content>
          <AnimatePresence>
            {overlayOpen ? (
              <motion.div className="fixed inset-0 z-40" exit={{ pointerEvents: "none" }} key="library-overlay">
                <motion.div
                  animate={{ opacity: 1 }}
                  aria-hidden="true"
                  className="absolute inset-0 bg-bg-deep/70"
                  exit={{ opacity: 0, transition: { duration: 0.2, ease: EXIT_EASE } }}
                  initial={{ opacity: 0 }}
                  onClick={() => setOverlayOpen(false)}
                  transition={{ duration: 0.24, ease: ENTER_EASE }}
                />
                <motion.div
                  animate={{ opacity: 1, x: 0 }}
                  aria-label="Library"
                  aria-modal="true"
                  className="absolute inset-y-0 left-0 border-r border-edge-faint shadow-lg"
                  exit={{ opacity: 0, x: -20, transition: { duration: 0.22, ease: EXIT_EASE } }}
                  initial={{ opacity: 0, x: -28 }}
                  ref={overlayRef}
                  role="dialog"
                  transition={{ duration: 0.36, ease: ENTER_EASE }}
                >
                  {renderSidebar("overlay")}
                </motion.div>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>
      ) : collapsed ? (
        <div className="flex h-dvh">
          <button
            aria-label="Expand sidebar"
            className="fixed left-3 top-3 z-30 flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
            onClick={() => setCollapsed(false)}
            type="button"
          >
            <PanelLeft aria-hidden="true" size={16} />
          </button>
          <Content className="m-2 min-w-0 flex-1 overflow-y-auto rounded-sheet bg-bg ring-1 ring-edge-faint [view-transition-name:sheet]">{children}</Content>
        </div>
      ) : (
        <div className="flex h-dvh">
          {/* The docked library needs a bypass before its repeated navigation. */}
          <SkipToContent />
          {renderSidebar("docked")}
          <Content className="my-2 mr-2 min-w-0 flex-1 overflow-y-auto rounded-sheet bg-bg ring-1 ring-edge-faint [view-transition-name:sheet]">{children}</Content>
        </div>
      )}
    </AppShellContext.Provider>
  );
}
const CONTENT_ID = "page-content";

// Pages own their main landmark; the shared skip target must not nest another one.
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

function readCollapsed(): boolean {
  return window.localStorage.getItem(COLLAPSE_KEY) === "true";
}
