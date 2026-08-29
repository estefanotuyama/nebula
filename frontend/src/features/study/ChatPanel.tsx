import { useRef, useState } from "react";
import { FileText, Link2 } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { ChatMarkdown } from "@/components/Markdown";
import { attachStudySource, cancelRun, isRetriableFailure } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";
import { useFollowLatest } from "@/lib/useFollowLatest";

import { JumpToLatest } from "./JumpToLatest";
import { RunTrace } from "./RunTrace";
import type {
  ActionChipView,
  CanvasBlock,
  RunToolActivity,
  SendMessageCommand,
  SourceStatusView,
  ToolActivityStep,
} from "./types";

function sourceLabel(source: SourceStatusView): string {
  switch (source.status) {
    case "uploaded":
    case "parsing":
      return `Preparing ${source.filename}…`;
    case "ready":
      return source.page_count === null
        ? `${source.filename} · ready`
        : `${source.filename} · ${source.page_count} pages ready`;
    case "failed":
      return `${source.filename} could not be read`;
  }
}

type ChatPanelProps = {
  state: StudyStreamState;
  pinnedBlock: CanvasBlock | null;
  onClearPinnedBlock: () => void;
  onSendMessage: (command: SendMessageCommand) => Promise<void>;
  onActionChip: (chip: ActionChipView) => Promise<void>;
  // Undefined until the learner pins a block, so opening a study never steals the caret.
  composerFocusSignal?: number;
};

export function ChatPanel({
  state,
  pinnedBlock,
  onClearPinnedBlock,
  onSendMessage,
  onActionChip,
  composerFocusSignal,
}: ChatPanelProps) {
  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [stoppingRunId, setStoppingRunId] = useState<string | null>(null);
  const [stopError, setStopError] = useState<string | null>(null);
  const runClock = useRunClocks();
  const activeRunId = state.active_run?.id ?? null;
  const transcriptRef = useRef<HTMLDivElement>(null);
  // The rail is a transcript, so it opens on its latest turn. Following from the bottom edge is the
  // hook's own rule and is shared with the canvas.
  const follow = useFollowLatest(transcriptRef, true);

  const attach = async (file: File) => {
    setAttachError(null);
    try {
      await attachStudySource(state.id, file);
    } catch (error) {
      setAttachError(error instanceof Error ? error.message : "The source could not be attached.");
    }
  };

  const send = async (content: string) => {
    if (content === "" || activeRunId !== null) {
      return;
    }
    setIsSending(true);
    setSendError(null);
    try {
      await onSendMessage({
        content,
        pinned_block_id: pinnedBlock?.id ?? null,
        client_message_id: crypto.randomUUID(),
      });
    } catch (error) {
      // A server that refused this message refuses it identically the next time, so "Try again" is
      // an instruction that cannot work. isRetriableFailure is the line the app already draws.
      setSendError(
        isRetriableFailure(error)
          ? "Your message could not be sent. Try again."
          : "Your message could not be sent. Try rewriting it.",
      );
      throw new Error("send failed"); // signals the Composer to keep the drafted text
    } finally {
      setIsSending(false);
    }
  };

  // Cancellation is cooperative: the run only observes the flag between steps, so the control has
  // to say the request landed rather than sit live while nothing visibly changes.
  const stop = async () => {
    if (activeRunId === null) {
      return;
    }
    setStopError(null);
    setStoppingRunId(activeRunId);
    try {
      await cancelRun(activeRunId);
    } catch {
      setStoppingRunId(null);
      setStopError("The tutor could not be stopped. Try again.");
    }
  };

  const chips: ComposerChip[] = [
    ...state.sources.map((source) => ({
      id: source.id,
      label: sourceLabel(source),
      icon: FileText,
      tone: source.status === "failed" ? ("warning" as const) : ("default" as const),
    })),
    ...(pinnedBlock === null
      ? []
      : [
          {
            id: "pinned",
            label: `Referencing: ${pinnedBlock.semantic_label}`,
            icon: Link2,
            onRemove: onClearPinnedBlock,
          },
        ]),
  ];
  const activeSteps = activityForRun(state.tool_activity, activeRunId);
  const activePartial = state.partial_chat?.run_id === activeRunId ? state.partial_chat : null;
  const activePhase = activePartial?.phase ?? "awaiting";
  const activeClock = runClock.start(activeRunId);
  const failedClock = runClock.finish(state.run_error?.run_id ?? null);
  const partialText = activePartial?.text ?? "";
  const showActiveTurn =
    activeRunId !== null &&
    !state.messages.some((message) => message.role === "assistant" && message.run_id === activeRunId);
  // Two empty rails. Covered-empty is the third canvas case, not a third rail: taught line, no autofocus. §7.3.
  const lessonOnCanvas = state.blocks.length > 0 || state.topic?.current_item_covered === true;
  const railEmpty =
    state.messages.length === 0 &&
    !showActiveTurn &&
    state.run_error === null &&
    state.action_chips.length === 0;

  // min-w-0 on the section is load-bearing: as a flex item it defaults to min-width:auto and so
  // refuses to shrink below its content's min-content width. A code block or table then blows it
  // wider than the rail (measured 665px inside a 504px rail), every message's max-w-% resolves
  // against that wrong width, and <main>'s overflow-hidden clips the result instead of scrolling.
  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 min-w-0 flex-1 flex-col bg-bg-elev">
      <div className="relative flex min-h-0 flex-1 flex-col">
        {/* Overflow is pointer-only unless this region can take focus. Common-case turns have no
            focusable descendants (RunTrace is a button only when multi-step). WCAG 2.1.1. */}
        <div
          className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-6"
          onScroll={follow.onScroll}
          ref={transcriptRef}
          tabIndex={0}
        >
          {!railEmpty ? null : (
            <p className="text-sm text-fg-muted">
              {lessonOnCanvas
                ? "Questions about this lesson appear here."
                : "Your conversation with the tutor appears here."}
            </p>
          )}
          {state.messages.map((message) =>
            message.role === "user" ? (
              // w-fit, because max-width caps a bubble but cannot shrink one: a block-level article
              // drew a 394px slab around the 35px of ink in "hello".
              <article
                className="ml-auto w-fit max-w-[85%] rounded-xl bg-surface-2 px-4 py-2.5 text-fg"
                key={message.id}
              >
                <ChatMarkdown>{message.content}</ChatMarkdown>
              </article>
            ) : (
              <TutorTurn
                key={message.id}
                clock={runClock.finish(message.run_id)}
                content={message.content}
                steps={activityForRun(state.tool_activity, message.run_id)}
              />
            ),
          )}
          {!showActiveTurn ? null : (
            <div className="max-w-[92%] space-y-2 text-fg-secondary">
              <RunTrace
                endedMs={activeClock?.ended ?? null}
                failure={null}
                phase={activePhase}
                startedMs={activeClock?.started ?? null}
                steps={activeSteps}
              />
              {partialText === "" ? null : (
                <ChatMarkdown>{partialText}</ChatMarkdown>
              )}
            </div>
          )}
          {state.run_error === null ? null : (
            <div className="max-w-[92%]">
              <RunTrace
                endedMs={failedClock?.ended ?? null}
                failure={state.run_error}
                phase={null}
                startedMs={failedClock?.started ?? null}
                steps={activityForRun(state.tool_activity, state.run_error.run_id)}
              />
            </div>
          )}
          {state.action_chips.map((chip) => (
            <button
              className="rounded-lg border border-edge bg-surface px-3 py-2 text-sm text-fg transition-colors hover:bg-surface-2"
              key={`${chip.kind}-${chip.target_id}`}
              onClick={() => void onActionChip(chip)}
              type="button"
            >
              {chip.label}
            </button>
          ))}
        </div>
        <JumpToLatest onClick={follow.jumpToLatest} show={follow.hasNewBelow} />
      </div>
      <div className="p-3">
        {/* A taught canvas is already a lesson; autofocus is the unstarted orientation. §7.3. */}
        <Composer
          autoFocus={!lessonOnCanvas && state.messages.length === 0}
          busy={isSending}
          chips={chips}
          disabled={activeRunId !== null}
          focusSignal={composerFocusSignal}
          error={sendError ?? attachError ?? stopError}
          onAttach={(file) => void attach(file)}
          onStop={activeRunId === null ? undefined : () => void stop()}
          onSubmit={send}
          placeholder={
            activeRunId === null
              ? "Ask a question or continue the lesson"
              : "Wait for the tutor to finish this turn"
          }
          stopping={stoppingRunId !== null && stoppingRunId === activeRunId}
        />
      </div>
    </section>
  );
}

function TutorTurn({
  clock,
  content,
  steps,
}: {
  clock: RunClock | null;
  content: string;
  steps: ToolActivityStep[];
}) {
  return (
    <article className="max-w-[92%] space-y-2 text-fg-secondary">
      <RunTrace
        endedMs={clock?.ended ?? null}
        failure={null}
        phase={null}
        startedMs={clock?.started ?? null}
        steps={steps}
      />
      <ChatMarkdown>{content}</ChatMarkdown>
    </article>
  );
}

type RunClock = { started: number; ended: number | null };

// The backend's run.started payload carries no timestamp, so the elapsed clock is a client
// measurement of the wait the learner actually sat through. It lives above the trace because the
// live header and the settled header of one run are different component instances: the active turn
// unmounts the moment that run's chat.message lands.
function useRunClocks() {
  const clocks = useRef(new Map<string, RunClock>()).current;
  return {
    start(runId: string | null): RunClock | null {
      if (runId === null) {
        return null;
      }
      const clock = clocks.get(runId) ?? { started: Date.now(), ended: null };
      clocks.set(runId, clock);
      return clock;
    },
    finish(runId: string | null): RunClock | null {
      const clock = runId === null ? undefined : clocks.get(runId);
      if (clock === undefined) {
        return null;
      }
      clock.ended ??= Date.now();
      return clock;
    },
  };
}

function activityForRun(activity: RunToolActivity[], runId: string | null): ToolActivityStep[] {
  if (runId === null) {
    return [];
  }
  return activity.find((item) => item.run_id === runId)?.steps ?? [];
}
