import { motion } from "framer-motion";
import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

import { Canvas } from "./canvas/Canvas";
import { ChatPanel } from "./ChatPanel";
import { useStudy } from "./studyContext";

type StudyPhase = "loading" | "chat_only" | "split";

const RAIL_STORAGE_KEY = "nebula.study.rail-width";
const DEFAULT_RAIL_WIDTH = 35;

export function StudyLoadingShell() {
  const phase: StudyPhase = "loading";
  return (
    <main
      aria-label="Study"
      className="h-dvh bg-bg px-6 py-12 text-fg-muted"
      data-phase={phase}
    >
      Loading study…
    </main>
  );
}

export function StudyShell() {
  const {
    state,
    resyncError,
    pinnedBlock,
    pinBlock,
    clearPinnedBlock,
    memoryUndo,
    sendMessage,
    submitInteraction,
    undoMemory,
  } = useStudy();
  const openedWithBlocks = useRef(state.blocks.length > 0);
  const [phase, setPhase] = useState<StudyPhase>(() =>
    openedWithBlocks.current ? "split" : "chat_only",
  );
  const [animateSplit, setAnimateSplit] = useState(false);
  const [railWidth, setRailWidth] = useState(readStoredRailWidth);
  const layoutRef = useRef<HTMLDivElement>(null);
  const resizeCleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (phase !== "chat_only" || state.blocks.length === 0) {
      return;
    }
    setAnimateSplit(true);
    setPhase("split");
  }, [phase, state.blocks.length]);

  useEffect(() => {
    window.localStorage.setItem(RAIL_STORAGE_KEY, String(railWidth));
  }, [railWidth]);

  useEffect(
    () => () => {
      resizeCleanupRef.current?.();
    },
    [],
  );

  const startResize = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const layout = layoutRef.current;
    if (layout === null) {
      return;
    }
    const bounds = layout.getBoundingClientRect();
    const updateRailWidth = (clientX: number) => {
      setRailWidth(
        clampRailWidth(((clientX - bounds.left) / bounds.width) * 100),
      );
    };
    const onPointerMove = (moveEvent: globalThis.PointerEvent) =>
      updateRailWidth(moveEvent.clientX);
    const onPointerUp = () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      resizeCleanupRef.current = null;
    };
    resizeCleanupRef.current?.();
    resizeCleanupRef.current = onPointerUp;
    updateRailWidth(event.clientX);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
  };

  return (
    <main
      aria-label="Study"
      className="relative h-dvh overflow-hidden bg-bg"
      data-phase={phase}
    >
      {resyncError === null ? null : (
        <p
          role="status"
          className="absolute inset-x-0 top-0 z-10 px-6 py-2 text-sm text-fg-muted"
        >
          {resyncError}
        </p>
      )}
      {memoryUndo === null ? null : (
        <aside
          aria-live="polite"
          className="absolute right-4 bottom-4 z-20 flex max-w-sm items-center gap-3 rounded-md border border-edge bg-surface-2 px-4 py-3 text-sm text-fg shadow-lg"
        >
          <span className="line-clamp-2">Memory updated: {memoryUndo.observation}</span>
          <button className="text-brand hover:text-brand-fg" onClick={() => void undoMemory()} type="button">
            Undo
          </button>
        </aside>
      )}
      {phase === "chat_only" ? (
        <div className="mx-auto flex h-full min-h-0 w-full max-w-3xl">
          <ChatPanel
            onClearPinnedBlock={clearPinnedBlock}
            onSendMessage={sendMessage}
            pinnedBlock={pinnedBlock}
            state={state}
          />
        </div>
      ) : (
        <motion.div
          animate={{
            gridTemplateColumns: `${railWidth}% 1rem minmax(0, 1fr)`,
            opacity: 1,
          }}
          className="grid h-full min-h-0 overflow-hidden"
          data-animate={animateSplit ? "enter" : "none"}
          initial={
            openedWithBlocks.current
              ? false
              : {
                  gridTemplateColumns: "100% 0rem minmax(0, 0fr)",
                  opacity: 0.96,
                }
          }
          ref={layoutRef}
          transition={{ duration: 0.45, ease: "easeOut" }}
        >
          <ChatPanel
            onClearPinnedBlock={clearPinnedBlock}
            onSendMessage={sendMessage}
            pinnedBlock={pinnedBlock}
            state={state}
          />
          <button
            aria-label="Resize chat rail"
            className="cursor-col-resize bg-edge-faint transition-colors hover:bg-brand-line"
            onPointerDown={startResize}
            role="separator"
            type="button"
          />
          <div className="min-h-0 min-w-0 overflow-y-auto bg-bg">
            <Canvas
              blocks={state.blocks}
              interactions={state.interactions}
              onPinBlock={pinBlock}
              onSubmitInteraction={submitInteraction}
            />
          </div>
        </motion.div>
      )}
    </main>
  );
}

function readStoredRailWidth(): number {
  const value = Number(window.localStorage.getItem(RAIL_STORAGE_KEY));
  return Number.isFinite(value) ? clampRailWidth(value) : DEFAULT_RAIL_WIDTH;
}

function clampRailWidth(value: number): number {
  return Math.min(50, Math.max(25, value));
}
