import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
} from "react";
import { FileQuestion, List, PanelLeft, X } from "lucide-react";

import { useAppShell } from "@/components/appShellContext";
import { startTopicLesson } from "@/lib/api";
import { navigate } from "@/lib/navigation";
import { useFollowLatest } from "@/lib/useFollowLatest";

import { Canvas } from "./canvas/Canvas";
import { ChatPanel } from "./ChatPanel";
import { JumpToLatest } from "./JumpToLatest";
import { citedSourceCount } from "./provenance";
import { useStudy } from "./studyContext";
import { TopicStrip } from "./TopicStrip";
import type { SourceStatusView, TopicStripView } from "./types";

const RAIL_STORAGE_KEY = "nebula.study.rail-width";
const CANVAS_ID = "study-canvas";
const DEFAULT_RAIL_WIDTH = 35;
const MIN_RAIL_WIDTH = 25;
const MAX_RAIL_WIDTH = 50;
// One percent of the split is a nudge at any window width; Home and End cover the whole range.
const RAIL_KEY_STEP = 1;

// The frame the loaded study will use, at the rail width it will use, so nothing jumps when the
// restore lands. Every shape rests at full opacity and the pulse only dims it, so a tab that never
// runs an animation frame still shows the layout.
export function StudyLoadingShell() {
  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg">
      <p className="sr-only" role="status">
        Loading study
      </p>
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-edge-faint px-4">
        <div className="size-7 shrink-0 animate-pulse rounded-md bg-surface-2" />
        <div className="h-3.5 w-40 max-w-[40%] animate-pulse rounded bg-surface-2" />
        <div className="ml-auto h-3.5 w-32 max-w-[30%] animate-pulse rounded bg-surface-2" />
      </header>
      <div className="flex min-h-0 flex-1">
        <aside
          className="flex min-h-0 min-w-[min(21.25rem,50%)] shrink-0 flex-col bg-bg-elev"
          style={{ width: `${readStoredRailWidth()}%` }}
        >
          <div className="min-h-0 flex-1 space-y-4 px-5 py-6">
            <div className="ml-auto h-9 w-2/3 animate-pulse rounded-xl bg-surface-2" />
            <div className="h-3.5 w-11/12 animate-pulse rounded bg-surface-2" />
            <div className="h-3.5 w-4/5 animate-pulse rounded bg-surface-2" />
          </div>
          <div className="p-3">
            <div className="h-20 rounded-[14px] border border-edge bg-surface" />
          </div>
        </aside>
        <div className="relative w-2 shrink-0">
          <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-edge-faint" />
        </div>
        {/* The canvas's own two tracks: prose centred at the measure, figures on the full pane. */}
        <div className="min-h-0 min-w-0 flex-1 space-y-6 py-8 pl-10 pr-6 lg:pr-10">
          <div className="mx-auto w-full max-w-lg space-y-3">
            <div className="h-8 w-3/4 animate-pulse rounded-md bg-surface-2" />
            <div className="h-3.5 w-full animate-pulse rounded bg-surface-2" />
            <div className="h-3.5 w-10/12 animate-pulse rounded bg-surface-2" />
          </div>
          <div className="h-44 animate-pulse rounded-xl bg-surface-2" />
        </div>
      </div>
    </main>
  );
}

// The route's other non-study state. Loading renders the frame it is about to fill; this one renders
// the frame it never will, and owes the thing the bare error page had no room for: a way back to the
// rest of the app, on the one route that never docks the sidebar. Muted rather than amber -- a study
// the learner deleted is an expected outcome, and UX.md 1.1 keeps amber for "the software broke".
export function StudyUnavailable() {
  const { openSidebar } = useAppShell();
  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-edge-faint px-4">
        <button
          aria-label="Open sidebar"
          className="flex size-7 shrink-0 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
          onClick={openSidebar}
          type="button"
        >
          <PanelLeft aria-hidden="true" size={16} />
        </button>
      </header>
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-4 px-6 text-center">
        <FileQuestion aria-hidden="true" className="text-fg-muted" size={28} />
        <div className="space-y-1">
          {/* This is the page's title, so it takes the treatment every page title takes: the app's
              serif voice, optically corrected, at the bottom of UX.md 1.2's 30-36px band. The tier
              it had was `text-base font-medium` -- the canvas's *sub-part* title, 16px system sans,
              smaller than the 18px body text on the canvas. */}
          <h1 className="serif text-3xl tracking-tight text-fg">This study could not be opened</h1>
          <p className="text-sm text-fg-muted">It may have been deleted.</p>
        </div>
        <button
          className="rounded-md border border-edge px-3 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => navigate("/")}
          type="button"
        >
          Back to home
        </button>
      </div>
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
    dismissMemoryUndo,
    compactionNotice,
    dismissCompactionNotice,
    sendMessage,
    submitInteraction,
    acceptPlan,
    undoMemory,
  } = useStudy();
  const { openSidebar } = useAppShell();
  const [flyoutOpen, setFlyoutOpen] = useState(false);
  const [lensOn, setLensOn] = useState(false);
  const [isResizing, setIsResizing] = useState(false);
  const [railWidth, setRailWidth] = useState(readStoredRailWidth);
  const [undoHeld, setUndoHeld] = useState(false);
  const layoutRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const resizeCleanupRef = useRef<(() => void) | null>(null);
  // A document opens at its beginning, which is the whole of what the canvas asks the hook for.
  // Following is the hook's own rule and is the same on both panes: from the bottom edge, where the
  // learner has no reading position to protect, and never from anywhere else — except an in-view
  // quiz answer, which is a reading position even there (UX.md §7.4).
  const followHoldToken = useFollowHoldToken(canvasRef, state.interactions);
  const canvasFollow = useFollowLatest(canvasRef, false, followHoldToken);
  // The composer already took a focus signal, wired to "New study" and to nothing else, so pinning
  // a block put a chip in the composer and left the caret wherever it was.
  const [pinFocusSignal, setPinFocusSignal] = useState<number | undefined>(undefined);
  const pinBlockAndFocusComposer = useCallback(
    (blockId: string) => {
      pinBlock(blockId);
      setPinFocusSignal((signal) => (signal ?? 0) + 1);
    },
    [pinBlock],
  );

  const acceptVisiblePlan = async (planId: string, version: number) => {
    await acceptPlan(planId, version);
  };

  const activateChip = async (chip: { kind: string; target_id: string }) => {
    if (chip.kind === "open_lesson") {
      navigate(`/studies/${chip.target_id}`);
      return;
    }
    if (chip.kind !== "start_first_lesson") {
      return;
    }
    const launch = await startTopicLesson(chip.target_id, null, crypto.randomUUID());
    navigate(launch.route);
  };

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

  // 8s, the same as the delete undo toast this one copies: both are an undo offer, and both stop
  // being one long before the learner stops reading past them. Held while the learner is on it:
  // an offer that expires under the hand reaching for it was never eight seconds long.
  useEffect(() => {
    if (memoryUndo === null || undoHeld) {
      return;
    }
    const timer = window.setTimeout(dismissMemoryUndo, 8_000);
    return () => window.clearTimeout(timer);
  }, [memoryUndo, undoHeld, dismissMemoryUndo]);

  useEffect(
    () => () => {
      resizeCleanupRef.current?.();
    },
    [],
  );

  const startResize = (event: ReactPointerEvent<HTMLDivElement>) => {
    const layout = layoutRef.current;
    if (layout === null) {
      return;
    }
    // The default action of a splitter drag is a text selection that starts on the handle
    // and runs across the canvas. Cancel it on the pointer that begins the drag, and on
    // every move, or the highlight is already painted and survives pointerup.
    event.preventDefault();
    const bounds = layout.getBoundingClientRect();
    // The rail lives on the left, so its width is measured from the left edge to the pointer.
    const updateRailWidth = (clientX: number) => {
      setRailWidth(clampRailWidth(((clientX - bounds.left) / bounds.width) * 100));
    };
    const onPointerMove = (moveEvent: globalThis.PointerEvent) => {
      moveEvent.preventDefault();
      updateRailWidth(moveEvent.clientX);
    };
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

  // A focusable separator is the ARIA window splitter, which owes arrow-key operation as well as a
  // value: without it the rail is mouse-only and this is a tab stop that does nothing.
  const nudgeRail = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const next = keyedRailWidth(event.key, railWidth);
    if (next === null) {
      return;
    }
    event.preventDefault();
    setRailWidth(clampRailWidth(next));
  };

  const parsingSource = state.sources.find(isParsing) ?? null;
  const groundedSourceCount = citedSourceCount(state.blocks);

  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg">
      <SkipToCanvas />
      <TopBar
        groundedSourceCount={groundedSourceCount}
        hasBlocks={state.blocks.length > 0}
        lensOn={lensOn}
        onOpenFlyout={() => setFlyoutOpen(true)}
        onToggleLens={() => setLensOn((on) => !on)}
        onToggleSidebar={openSidebar}
        title={state.title}
        topic={state.topic}
      />
      <div className="flex min-h-0 flex-1" ref={layoutRef}>
        {/* Below ~340px the composer's attach and send buttons plus a pinned-block chip run out of
            room, and <main> clips rather than scrolls. The floor is capped at 50% -- clampRailWidth's
            own ceiling -- so it can never starve the canvas on a window too narrow for both. */}
        <aside
          className="flex min-h-0 min-w-[min(21.25rem,50%)] shrink-0"
          style={{ width: `${railWidth}%` }}
        >
          <ChatPanel
            composerFocusSignal={pinFocusSignal}
            onActionChip={activateChip}
            onClearPinnedBlock={clearPinnedBlock}
            onSendMessage={sendMessage}
            pinnedBlock={pinnedBlock}
            state={state}
          />
        </aside>
        <div
          aria-label="Resize chat rail"
          aria-orientation="vertical"
          aria-valuemax={MAX_RAIL_WIDTH}
          aria-valuemin={MIN_RAIL_WIDTH}
          aria-valuenow={Math.round(railWidth)}
          aria-valuetext={`${Math.round(railWidth)}%`}
          className="group relative w-2 shrink-0 cursor-col-resize focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onKeyDown={nudgeRail}
          onPointerDown={startResize}
          role="separator"
          tabIndex={0}
        >
          <span
            className={`absolute inset-y-0 left-1/2 w-px -translate-x-1/2 ${
              isResizing
                ? "bg-edge-strong"
                : "bg-edge-faint group-hover:bg-edge-strong group-focus-visible:bg-edge-strong"
            }`}
          />
          <span
            aria-hidden="true"
            className={`absolute left-1/2 top-1/2 h-5 w-[3px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-fg-faint ${
              isResizing
                ? "opacity-100"
                : "opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
            }`}
            data-testid="rail-resize-grab-mark"
          />
        </div>
        <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          {/* Overflow is pointer-only unless this region can take focus. Gutter pins leave the
              sequential walk; Left/Right from this pane reaches them. WCAG 2.1.1. */}
          <div
            className="min-h-0 flex-1 overflow-y-auto bg-bg"
            id={CANVAS_ID}
            onKeyDown={moveAlongGutterPins}
            onScroll={canvasFollow.onScroll}
            ref={canvasRef}
            tabIndex={0}
          >
            {state.blocks.length === 0 ? (
              <CanvasEmptyState
                conversationStarted={state.messages.length > 0}
                coveredEmpty={state.topic?.current_item_covered === true}
                parsingSource={parsingSource}
                runActive={state.active_run !== null}
              />
            ) : (
              <Canvas
                blocks={state.blocks}
                interactions={state.interactions}
                // After adopt, restore has a Topic and the next step is the rail chip, not Accept (§1.3).
                onAcceptPlan={state.topic === null ? acceptVisiblePlan : undefined}
                onPinBlock={pinBlockAndFocusComposer}
                onSubmitInteraction={submitInteraction}
                pinnedBlockId={pinnedBlock?.id ?? null}
                showProvenance={lensOn}
                sources={state.sources}
              />
            )}
          </div>
          <JumpToLatest onClick={canvasFollow.jumpToLatest} show={canvasFollow.hasNewBelow} />
        </div>
      </div>

      {state.topic === null ? null : (
        <TopicStrip onClose={() => setFlyoutOpen(false)} open={flyoutOpen} topic={state.topic} />
      )}

      {resyncError === null ? null : (
        <p className="absolute inset-x-0 top-12 z-10 px-6 py-2 text-sm text-fg-muted" role="status">
          {resyncError}
        </p>
      )}
      {memoryUndo === null ? null : (
        <aside
          aria-live="polite"
          className="absolute bottom-4 right-4 z-20 flex max-w-sm items-center gap-3 rounded-lg border border-edge bg-surface-2 px-4 py-3 text-sm text-fg shadow-lg"
          onBlur={() => setUndoHeld(false)}
          onFocus={() => setUndoHeld(true)}
          onMouseEnter={() => setUndoHeld(true)}
          onMouseLeave={() => setUndoHeld(false)}
        >
          <span className="line-clamp-2">Memory updated: {memoryUndo.observation}</span>
          <button
            className="font-medium text-fg-muted underline-offset-2 hover:text-fg hover:underline"
            onClick={() => void undoMemory()}
            type="button"
          >
            Undo
          </button>
          <button
            aria-label="Dismiss memory update"
            className="flex size-6 shrink-0 items-center justify-center rounded-md text-fg-muted hover:text-fg"
            onClick={dismissMemoryUndo}
            type="button"
          >
            <X aria-hidden="true" size={14} />
          </button>
        </aside>
      )}
      {compactionNotice === null ? null : (
        <aside
          aria-live="polite"
          className="absolute inset-x-0 top-16 z-20 mx-auto flex max-w-md items-center justify-between gap-3 rounded-lg border border-edge bg-surface-2 px-4 py-3 text-sm text-fg-muted shadow-lg"
        >
          <span>{compactionNotice}</span>
          <button
            aria-label="Dismiss notice"
            className="flex size-6 items-center justify-center rounded-md text-fg-muted hover:text-fg"
            onClick={dismissCompactionNotice}
            type="button"
          >
            <X aria-hidden="true" size={14} />
          </button>
        </aside>
      )}
    </main>
  );
}

type TopBarProps = {
  title: string;
  topic: TopicStripView | null;
  groundedSourceCount: number;
  hasBlocks: boolean;
  lensOn: boolean;
  onToggleSidebar: () => void;
  onOpenFlyout: () => void;
  onToggleLens: () => void;
};

function TopBar({
  title,
  topic,
  groundedSourceCount,
  hasBlocks,
  lensOn,
  onToggleSidebar,
  onOpenFlyout,
  onToggleLens,
}: TopBarProps) {
  return (
    <header className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-edge-faint px-4">
      <div className="flex min-w-0 items-center gap-2">
        <button
          aria-label="Open sidebar"
          className="flex size-7 shrink-0 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
          onClick={onToggleSidebar}
          type="button"
        >
          <PanelLeft aria-hidden="true" size={16} />
        </button>
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
          {topic === null ? null : (
            <>
              <button
                className="shrink-0 truncate text-fg-muted transition-colors hover:text-fg"
                onClick={() => navigate(`/topics/${topic.id}`)}
                type="button"
              >
                {topic.name}
              </button>
              <span aria-hidden="true" className="text-fg-ghost">
                /
              </span>
            </>
          )}
          <span className="truncate font-medium text-fg">{title}</span>
        </nav>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        {hasBlocks ? (
          <ProvenanceMark
            groundedSourceCount={groundedSourceCount}
            lensOn={lensOn}
            onToggleLens={onToggleLens}
          />
        ) : null}
        {topic === null ? null : topic.plan_item_count > 0 ? (
          <button
            className="text-[13px] text-fg-muted transition-colors hover:text-fg"
            onClick={onOpenFlyout}
            type="button"
          >
            {topic.covered_item_count}/{topic.plan_item_count} covered
          </button>
        ) : (
          <button
            aria-label="Open topic plan"
            className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
            onClick={onOpenFlyout}
            type="button"
          >
            <List aria-hidden="true" size={16} />
          </button>
        )}
      </div>
    </header>
  );
}

type ProvenanceMarkProps = {
  groundedSourceCount: number;
  lensOn: boolean;
  onToggleLens: () => void;
};

// The canvas-level resting mark, and the only control the lens gets: one focus stop in the chrome
// rather than one per block, because an annotation is not an action. With nothing grounded the lens
// would answer identically for every block, which is the same as marking none, so it is not offered.
// The top bar withholds this entirely when the canvas is empty: there is no lesson to provenance.
function ProvenanceMark({ groundedSourceCount, lensOn, onToggleLens }: ProvenanceMarkProps) {
  if (groundedSourceCount === 0) {
    return <p className="text-[13px] text-fg-muted">From the tutor’s own knowledge</p>;
  }
  return (
    <button
      aria-pressed={lensOn}
      className={`rounded-md px-2 py-1 text-[13px] transition-colors ${
        lensOn ? "bg-surface-2 text-fg" : "text-fg-muted hover:text-fg"
      }`}
      onClick={onToggleLens}
      type="button"
    >
      Grounded in {groundedSourceCount} {groundedSourceCount === 1 ? "source" : "sources"}
    </button>
  );
}

type CanvasEmptyStateProps = {
  runActive: boolean;
  conversationStarted: boolean;
  coveredEmpty: boolean;
  parsingSource: SourceStatusView | null;
};

// No title here. The top bar already names the study and persists through scroll, and before the
// first composition the title is still the placeholder -- rendering it would make "Untitled study"
// the largest thing on the canvas for the whole wait. The lesson's own opening heading names the
// canvas, which is what the heading constraint in the compose brief exists to guarantee.
function CanvasEmptyState({
  runActive,
  conversationStarted,
  coveredEmpty,
  parsingSource,
}: CanvasEmptyStateProps) {
  // The invitation is only an invitation until the learner has taken it: keyed off blocks alone, a
  // study where they had already spoken told them to do the thing they had just done. Covered empty
  // is a third case: the plan already calls the lesson done, so "send a message to begin" is a lie.
  const caption = runActive
    ? "Your tutor is preparing the lesson…"
    : coveredEmpty
      ? "This lesson is covered, but the canvas is empty."
      : conversationStarted
        ? "The canvas fills as the lesson unfolds."
        : "Send a message to begin. The canvas fills as the lesson unfolds.";
  return (
    <div className="flex h-full flex-col items-center justify-center px-8 py-10 text-center">
      <p className={`max-w-md text-sm text-fg-muted ${runActive ? "animate-pulse" : ""}`}>{caption}</p>
      {parsingSource === null ? null : (
        <p className="mt-3 rounded-full bg-surface-2 px-3 py-1 text-xs text-fg-muted">
          Preparing {parsingSource.filename}…
        </p>
      )}
    </div>
  );
}

function isParsing(source: SourceStatusView): boolean {
  return source.status === "uploaded" || source.status === "parsing";
}

function useFollowHoldToken(
  paneRef: RefObject<HTMLElement | null>,
  interactions: readonly { event_id: string; block_id: string }[],
): string {
  // Restore is not a new answer: only interactions that arrive after mount arm a hold.
  const seenIds = useRef(new Set(interactions.map((item) => item.event_id)));
  const tokenRef = useRef("");
  // During this render, not in a layout effect: the compose Check starts can land in the
  // same React update as interaction.recorded (FAKE_MODEL is fast enough). A token set
  // after follow-latest has already run is how the viewport left the grade (UX.md §7.4).
  const pane = paneRef.current;
  for (const interaction of interactions) {
    if (seenIds.current.has(interaction.event_id)) {
      continue;
    }
    seenIds.current.add(interaction.event_id);
    if (pane !== null && blockIntersectsPane(pane, interaction.block_id)) {
      tokenRef.current = interaction.event_id;
    }
  }
  return tokenRef.current;
}

function blockIntersectsPane(pane: HTMLElement, blockId: string): boolean {
  const node = pane.querySelector(`[data-block-id="${CSS.escape(blockId)}"]`);
  if (!(node instanceof HTMLElement)) {
    return false;
  }
  const paneBox = pane.getBoundingClientRect();
  const nodeBox = node.getBoundingClientRect();
  return nodeBox.bottom > paneBox.top && nodeBox.top < paneBox.bottom;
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
  return Math.min(MAX_RAIL_WIDTH, Math.max(MIN_RAIL_WIDTH, value));
}

function keyedRailWidth(key: string, current: number): number | null {
  switch (key) {
    case "ArrowLeft":
      return current - RAIL_KEY_STEP;
    case "ArrowRight":
      return current + RAIL_KEY_STEP;
    case "Home":
      return MIN_RAIL_WIDTH;
    case "End":
      return MAX_RAIL_WIDTH;
    default:
      return null;
  }
}

function moveAlongGutterPins(event: ReactKeyboardEvent<HTMLDivElement>) {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
    return;
  }
  const target = event.target as HTMLElement;
  if (target.closest("input, textarea, select") !== null) {
    return;
  }
  const pins = [
    ...event.currentTarget.querySelectorAll<HTMLButtonElement>(
      'button[aria-label="Ask about this"]',
    ),
  ];
  if (pins.length === 0) {
    return;
  }
  const onScroller = target === event.currentTarget;
  const index = pins.indexOf(target as HTMLButtonElement);
  if (!onScroller && index === -1) {
    return;
  }
  event.preventDefault();
  if (onScroller) {
    pins[event.key === "ArrowRight" ? 0 : pins.length - 1]?.focus();
    return;
  }
  const delta = event.key === "ArrowRight" ? 1 : -1;
  pins[(index + delta + pins.length) % pins.length]?.focus();
}

function SkipToCanvas() {
  return (
    <a
      className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:border focus:border-edge focus:bg-surface-2 focus:px-3 focus:py-2 focus:text-sm focus:text-fg"
      href={`#${CANVAS_ID}`}
    >
      Skip to canvas
    </a>
  );
}
