import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

import { Canvas } from "./canvas/Canvas";
import { ChatPanel } from "./ChatPanel";
import { useStudy } from "./studyContext";
import { TopicStrip } from "./TopicStrip";
import { startTopicLesson } from "@/lib/api";
import { navigate } from "@/lib/navigation";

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
    compactionNotice,
    dismissCompactionNotice,
    sendMessage,
    submitInteraction,
    acceptPlan,
    undoMemory,
  } = useStudy();
  const openedWithBlocks = useRef(state.blocks.length > 0);
  const [phase, setPhase] = useState<StudyPhase>(() =>
    openedWithBlocks.current ? "split" : "chat_only",
  );
  const [animateSplit, setAnimateSplit] = useState(false);
  const [railEntering, setRailEntering] = useState(false);
  const [isResizing, setIsResizing] = useState(false);
  const [railWidth, setRailWidth] = useState(readStoredRailWidth);
  const layoutRef = useRef<HTMLDivElement>(null);
  const resizeCleanupRef = useRef<(() => void) | null>(null);
  const contentHeight = state.topic === null ? "h-full" : "mt-16 h-[calc(100dvh-4rem)]";

  const acceptVisiblePlan = async (planId: string, version: number) => {
    const receipt = await acceptPlan(planId, version);
    navigate(`/topics/${receipt.topic_id}`);
  };

  const activateChip = async (chip: { kind: string; target_id: string }) => {
    if (chip.kind !== "start_first_lesson") {
      return;
    }
    const launch = await startTopicLesson(chip.target_id, null, crypto.randomUUID());
    navigate(launch.route);
  };

  useEffect(() => {
    if (phase !== "chat_only" || state.blocks.length === 0) {
      return;
    }
    setAnimateSplit(true);
    setRailEntering(true);
    setPhase("split");
  }, [phase, state.blocks.length]);

  // The entrance is CSS-driven: the inline style always holds the resting width, so the split
  // layout stays correct even when no animation frame ever runs (hidden tab, reduced motion).
  useEffect(() => {
    if (!railEntering) {
      return;
    }
    const timer = window.setTimeout(() => setRailEntering(false), 50);
    return () => window.clearTimeout(timer);
  }, [railEntering]);

  useEffect(() => {
    window.localStorage.setItem(RAIL_STORAGE_KEY, String(railWidth));
  }, [railWidth]);

  useEffect(() => {
    if (compactionNotice === null) {
      return;
    }
    const timer = window.setTimeout(dismissCompactionNotice, 6_000);
    return () => window.clearTimeout(timer);
  }, [compactionNotice, dismissCompactionNotice]);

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
      setIsResizing(false);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      resizeCleanupRef.current = null;
    };
    resizeCleanupRef.current?.();
    resizeCleanupRef.current = onPointerUp;
    setIsResizing(true);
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
      {compactionNotice === null ? null : (
        <aside
          aria-live="polite"
          className="absolute inset-x-0 top-0 z-20 mx-auto mt-4 flex max-w-md items-center justify-between gap-3 rounded-md border border-edge bg-surface-2 px-4 py-3 text-sm text-fg-muted shadow-lg"
        >
          <span>{compactionNotice}</span>
          <button
            aria-label="Dismiss notice"
            className="text-fg-muted hover:text-fg"
            onClick={dismissCompactionNotice}
            type="button"
          >
            ×
          </button>
        </aside>
      )}
      {state.topic === null ? null : <TopicStrip topic={state.topic} />}
      {phase === "chat_only" ? (
        <div className={`mx-auto flex min-h-0 w-full max-w-3xl ${contentHeight}`}>
          <ChatPanel
            onActionChip={activateChip}
            onClearPinnedBlock={clearPinnedBlock}
            onSendMessage={sendMessage}
            pinnedBlock={pinnedBlock}
            state={state}
          />
        </div>
      ) : (
        <div
          className={`flex min-h-0 overflow-hidden transition-opacity duration-[450ms] ease-out ${contentHeight}`}
          data-animate={animateSplit ? "enter" : "none"}
          ref={layoutRef}
          style={{ opacity: railEntering ? 0.96 : 1 }}
        >
          <div
            className={`flex min-h-0 min-w-0 shrink-0 ${
              isResizing ? "" : "transition-[width] duration-[450ms] ease-out"
            }`}
            style={{ width: railEntering ? "100%" : `${railWidth}%` }}
          >
            <ChatPanel
              onActionChip={activateChip}
              onClearPinnedBlock={clearPinnedBlock}
              onSendMessage={sendMessage}
              pinnedBlock={pinnedBlock}
              state={state}
            />
          </div>
          <button
            aria-label="Resize chat rail"
            className="w-4 shrink-0 cursor-col-resize bg-edge-faint transition-colors hover:bg-brand-line"
            onPointerDown={startResize}
            role="separator"
            type="button"
          />
          <div className="min-h-0 min-w-0 flex-1 overflow-y-auto bg-bg">
            <Canvas
              blocks={state.blocks}
              interactions={state.interactions}
              onPinBlock={pinBlock}
              onSubmitInteraction={submitInteraction}
              onAcceptPlan={acceptVisiblePlan}
            />
          </div>
        </div>
      )}
    </main>
  );
}

function readStoredRailWidth(): number {
  const stored = window.localStorage.getItem(RAIL_STORAGE_KEY);
  if (stored === null || stored.trim() === "") {
    return DEFAULT_RAIL_WIDTH;
  }
  const value = Number(stored);
  return Number.isFinite(value) ? clampRailWidth(value) : DEFAULT_RAIL_WIDTH;
}

function clampRailWidth(value: number): number {
  return Math.min(50, Math.max(25, value));
}
