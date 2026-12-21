import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
} from "react";
import { FileQuestion, List, PanelLeft } from "lucide-react";

import { useAppShell } from "@/components/appShellContext";
import { NebulaMark } from "@/components/NebulaMark";
import { startTopicLesson } from "@/lib/api";
import { navigate } from "@/lib/navigation";
import { useFollowLatest } from "@/lib/useFollowLatest";

import { Canvas } from "./canvas/Canvas";
import { SelectionAsk } from "./canvas/SelectionAsk";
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
const RAIL_KEY_STEP = 1;

// Resting skeleton shapes remain visible when animation is suspended.
export function StudyLoadingShell() {
  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg-elev">
      <p className="sr-only" role="status">
        Loading study
      </p>
      <header className="flex h-12 shrink-0 items-center gap-3 px-4">
        <div className="size-7 shrink-0 animate-pulse rounded-md bg-surface-2" />
        <div className="h-3.5 w-40 max-w-[40%] animate-pulse rounded bg-surface-2" />
        <div className="ml-auto h-3.5 w-32 max-w-[30%] animate-pulse rounded bg-surface-2" />
      </header>
      <div className="flex min-h-0 flex-1">
        <aside
          className="flex min-h-0 min-w-[min(21.25rem,50%)] shrink-0 flex-col"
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
        <div className="w-2 shrink-0" />
        <div className="mb-2 mr-2 min-h-0 min-w-0 flex-1 space-y-6 rounded-sheet bg-bg py-8 pl-10 pr-6 ring-1 ring-edge-faint [view-transition-name:sheet] lg:pr-10">
          <div className="mx-auto w-full max-w-2xl space-y-3">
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

export function StudyUnavailable() {
  const { openSidebar } = useAppShell();
  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg-elev">
      <header className="flex h-12 shrink-0 items-center gap-3 px-4">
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
          <h1 className="serif text-3xl tracking-tight text-fg">This study could not be opened</h1>
          <p className="text-sm text-fg-muted">It may have been deleted.</p>
        </div>
        <button
          className="rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => navigate("/")}
          type="button"
        >
          Back to home
        </button>
      </div>
    </main>
  );
}

export function StudyRestoreError({ onRetry, retrying }: { onRetry: () => void; retrying: boolean }) {
  const { openSidebar } = useAppShell();
  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg-elev">
      <header className="flex h-12 shrink-0 items-center gap-3 px-4">
        <button
          aria-label="Open sidebar"
          className="flex size-7 shrink-0 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg"
          onClick={openSidebar}
          type="button"
        >
          <PanelLeft aria-hidden="true" size={16} />
        </button>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="min-w-[min(21.25rem,50%)] shrink-0" style={{ width: `${readStoredRailWidth()}%` }} />
        <div className="w-2 shrink-0" />
        <div className="mb-2 mr-2 flex min-w-0 flex-1 flex-col items-center justify-center gap-4 rounded-sheet bg-bg px-6 text-center ring-1 ring-edge-faint [view-transition-name:sheet]">
          <div className="space-y-1">
            <h1 className="serif text-3xl tracking-tight text-fg">The study could not be loaded</h1>
            <p className="text-sm text-fg-muted" role="alert">Check your connection and try again.</p>
          </div>
          <button
            className="rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary hover:bg-surface disabled:opacity-60"
            disabled={retrying}
            onClick={onRetry}
            type="button"
          >
            {retrying ? "Retrying…" : "Retry loading study"}
          </button>
        </div>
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
    sendMessage,
    submitInteraction,
    acceptPlan,
  } = useStudy();
  const { openSidebar } = useAppShell();
  const [flyoutOpen, setFlyoutOpen] = useState(false);
  const [lensOn, setLensOn] = useState(false);
  const [isResizing, setIsResizing] = useState(false);
  const [railWidth, setRailWidth] = useState(readStoredRailWidth);
  const layoutRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const resizeCleanupRef = useRef<(() => void) | null>(null);
  const followHoldToken = useFollowHoldToken(canvasRef, state.interactions);
  const canvasFollow = useFollowLatest(
    canvasRef,
    false,
    followHoldToken,
    // A background report never moves the canvas; only what the learner asked for does.
    state.active_run === null || state.active_run.trigger === "work_settled" ? null : state.active_run.id,
  );
  const [pinFocusSignal, setPinFocusSignal] = useState<number | undefined>(undefined);
  const pinBlockAndFocusComposer = useCallback(
    (blockId: string) => {
      pinBlock(blockId);
      setPinFocusSignal((signal) => (signal ?? 0) + 1);
    },
    [pinBlock],
  );

  const revealBlock = useCallback((blockId: string) => {
    const node = canvasRef.current?.querySelector(`[data-block-id="${CSS.escape(blockId)}"]`);
    if (!(node instanceof HTMLElement)) {
      return;
    }
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    node.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
    // The wash a revision leaves also says "this one".
    node.classList.remove("motion-revise");
    void node.offsetWidth;
    node.classList.add("motion-revise");
  }, []);

  const acceptVisiblePlan = async (planId: string, version: number) => {
    await acceptPlan(planId, version);
  };

  const lessonRequest = useRef<{ topicId: string; requestId: string } | null>(null);

  const activateChip = async (chip: { kind: string; target_id: string }) => {
    if (chip.kind === "open_lesson") {
      navigate(`/studies/${chip.target_id}`);
      return;
    }
    if (chip.kind !== "start_first_lesson") {
      return;
    }
    if (lessonRequest.current?.topicId !== chip.target_id) {
      lessonRequest.current = { topicId: chip.target_id, requestId: crypto.randomUUID() };
    }
    const launch = await startTopicLesson(chip.target_id, null, lessonRequest.current.requestId);
    lessonRequest.current = null;
    navigate(launch.route);
  };

  useEffect(() => {
    window.localStorage.setItem(RAIL_STORAGE_KEY, String(railWidth));
  }, [railWidth]);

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
    // Prevent the splitter drag from selecting lesson text.
    event.preventDefault();
    const bounds = layout.getBoundingClientRect();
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

  const nudgeRail = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const next = keyedRailWidth(event.key, railWidth);
    if (next === null) {
      return;
    }
    event.preventDefault();
    setRailWidth(clampRailWidth(next));
  };

  // Blocks present at load render at rest; everything that arrives afterwards enters.
  const [loadedBlocks] = useState(state.blocks);
  const parsingSource = state.sources.find(isParsing) ?? null;
  const discussedBlockIds = new Set(state.messages.map((message) => message.pinned_block_id));
  const groundedSourceCount = citedSourceCount(state.blocks);

  return (
    <main aria-label="Study" className="flex h-dvh flex-col overflow-hidden bg-bg-elev">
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
        <aside
          className="flex min-h-0 min-w-[min(21.25rem,50%)] shrink-0"
          style={{ width: `${railWidth}%` }}
        >
          <ChatPanel
            composerFocusSignal={pinFocusSignal}
            onActionChip={activateChip}
            onClearPinnedBlock={clearPinnedBlock}
            onRevealBlock={revealBlock}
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
            aria-hidden="true"
            className={`absolute left-1/2 top-1/2 h-5 w-[3px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-fg-faint ${
              isResizing
                ? "opacity-100"
                : "opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
            }`}
            data-testid="rail-resize-grab-mark"
          />
        </div>
        <div className="relative mb-2 mr-2 flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-sheet bg-bg ring-1 ring-edge-faint [view-transition-name:sheet]">
          {/* The canvas scroll region remains keyboard reachable. */}
          <div
            className="min-h-0 flex-1 overflow-y-auto focus-visible:-outline-offset-2"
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
                discussedBlockIds={discussedBlockIds}
                loadedBlocks={loadedBlocks}
                interactions={state.interactions}
                onAcceptPlan={state.topic === null ? acceptVisiblePlan : undefined}
                onPinBlock={pinBlockAndFocusComposer}
                onSubmitInteraction={submitInteraction}
                pinnedBlockId={pinnedBlock?.id ?? null}
                showProvenance={lensOn}
                sources={state.sources}
              />
            )}
          </div>
          <SelectionAsk onAsk={pinBlockAndFocusComposer} paneRef={canvasRef} />
          <JumpToLatest onClick={canvasFollow.jumpToLatest} show={canvasFollow.hasNewBelow} />
        </div>
      </div>

      {state.topic === null ? null : (
        <TopicStrip onClose={() => setFlyoutOpen(false)} open={flyoutOpen} topic={state.topic} />
      )}

      {resyncError === null ? null : (
        <p
          className="motion-jump-in absolute left-1/2 top-14 z-10 flex -translate-x-1/2 items-center gap-2 rounded-full bg-surface px-3 py-1.5 text-sm text-fg-muted shadow-lg ring-1 ring-edge"
          role="status"
        >
          <NebulaMark mode="thinking" size={14} />
          {resyncError}
        </p>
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
    <header className="flex h-12 shrink-0 items-center justify-between gap-3 px-4">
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
          <span className="truncate font-medium text-fg [view-transition-name:study-title]">{title}</span>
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
          <CoveragePill
            covered={topic.covered_item_count}
            onOpen={onOpenFlyout}
            topicId={topic.id}
            total={topic.plan_item_count}
          />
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

const CELEBRATED_KEY = "nebula.topic-celebrated.";

// Coverage that rises while the learner watches springs, rolls and pings; finishing a topic bursts once.
function CoveragePill({
  topicId,
  covered,
  total,
  onOpen,
}: {
  topicId: string;
  covered: number;
  total: number;
  onOpen: () => void;
}) {
  const previous = useRef(covered);
  const [rises, setRises] = useState(0);
  const [celebrating, setCelebrating] = useState(false);

  useEffect(() => {
    if (covered > previous.current) {
      setRises((count) => count + 1);
      const key = `${CELEBRATED_KEY}${topicId}`;
      if (covered === total && window.localStorage.getItem(key) === null) {
        window.localStorage.setItem(key, "1");
        setCelebrating(true);
      }
    }
    previous.current = covered;
  }, [covered, topicId, total]);

  const done = covered === total;
  return (
    <button
      className={`relative flex h-7 items-center gap-2.5 rounded-full px-3 text-[13px] ring-1 transition-colors duration-500 ${
        done ? "bg-fg text-bg-deep ring-transparent" : "bg-bg text-fg-secondary ring-edge-faint hover:text-fg"
      }`}
      onClick={onOpen}
      type="button"
    >
      {rises > 0 ? (
        <span aria-hidden="true" className="motion-ping pointer-events-none absolute inset-0 rounded-full" key={rises} />
      ) : null}
      {done ? <NebulaMark mode={celebrating ? "burst" : "still"} size={14} /> : null}
      <span
        aria-hidden="true"
        className={`flex h-1 w-11 overflow-hidden rounded-full ${done ? "bg-bg-deep/20" : "bg-surface-3"}`}
      >
        <span
          className={`rounded-full transition-[width] duration-[900ms] ease-spring ${done ? "bg-bg-deep" : "bg-fg"}`}
          style={{ width: `${(100 * covered) / total}%` }}
        />
      </span>
      <span>
        <span className={`inline-block ${rises > 0 ? "motion-roll-in" : ""}`} key={covered}>
          {covered}
        </span>{" "}
        of {total} covered
      </span>
    </button>
  );
}

type ProvenanceMarkProps = {
  groundedSourceCount: number;
  lensOn: boolean;
  onToggleLens: () => void;
};

// One canvas-level control exposes provenance without adding a focus stop per block.
function ProvenanceMark({ groundedSourceCount, lensOn, onToggleLens }: ProvenanceMarkProps) {
  if (groundedSourceCount === 0) {
    return null;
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
      Citations
    </button>
  );
}

type CanvasEmptyStateProps = {
  runActive: boolean;
  conversationStarted: boolean;
  coveredEmpty: boolean;
  parsingSource: SourceStatusView | null;
};

function CanvasEmptyState({
  runActive,
  conversationStarted,
  coveredEmpty,
  parsingSource,
}: CanvasEmptyStateProps) {
  const caption = runActive
    ? "Your tutor is preparing the lesson…"
    : coveredEmpty
      ? "This lesson is covered, but the canvas is empty."
      : conversationStarted
        ? "The canvas fills as the lesson unfolds."
        : "Send a message to begin. The canvas fills as the lesson unfolds.";
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 px-8 py-10 text-center">
      {runActive ? (
        <span className="text-fg-secondary">
          <NebulaMark mode="composing" size={40} />
        </span>
      ) : null}
      <p className={`max-w-md text-sm text-fg-muted ${runActive ? "shimmer-text" : ""}`}>{caption}</p>
      {parsingSource === null ? null : (
        <p className="rounded-full bg-surface-2 px-3 py-1 text-xs text-fg-muted">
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
  // Restored interactions must not arm a new follow hold.
  const seenIds = useRef(new Set(interactions.map((item) => item.event_id)));
  const tokenRef = useRef("");
  // Arm during render so an interaction and its append cannot race the follow decision.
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
