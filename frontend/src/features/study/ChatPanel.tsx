import { Fragment, useEffect, useRef, useState } from "react";
import { FileText, Link2 } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { ChatMarkdown } from "@/components/Markdown";
import { attachStudySource, cancelRun, deleteStudySource, isRetriableFailure } from "@/lib/api";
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

function removalPrompt(source: SourceStatusView): string {
  if (source.scope === "topic") {
    return `Remove ${source.filename} from this topic? Future lessons in this topic will stop using it. The accepted plan and existing canvas stay unchanged.`;
  }
  return `Remove ${source.filename} from this study? Existing canvas content stays.`;
}

type SourceRemoval = {
  sourceId: string;
  busy: boolean;
  error: string | null;
};

type ChatPanelProps = {
  state: StudyStreamState;
  pinnedBlock: CanvasBlock | null;
  onClearPinnedBlock: () => void;
  onSendMessage: (command: SendMessageCommand) => Promise<void>;
  onActionChip: (chip: ActionChipView) => Promise<void>;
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
  const [sourceRemoval, setSourceRemoval] = useState<SourceRemoval | null>(null);
  const [stoppingRunId, setStoppingRunId] = useState<string | null>(null);
  const [stopError, setStopError] = useState<string | null>(null);
  const attachmentQueue = useRef(Promise.resolve());
  const runClock = useRunClocks();
  const activeRunId = state.active_run?.id ?? null;
  const transcriptRef = useRef<HTMLDivElement>(null);
  const follow = useFollowLatest(transcriptRef, true);

  const attach = async (file: File) => {
    setAttachError(null);
    try {
      await attachStudySource(state.id, file);
    } catch (error) {
      setAttachError(error instanceof Error ? error.message : "The source could not be attached.");
    }
  };

  const enqueueAttachment = (file: File) => {
    attachmentQueue.current = attachmentQueue.current.then(() => attach(file));
  };

  useEffect(() => {
    if (
      sourceRemoval !== null &&
      !state.sources.some((source) => source.id === sourceRemoval.sourceId)
    ) {
      setSourceRemoval(null);
    }
  }, [sourceRemoval, state.sources]);

  const removeSource = async (source: SourceStatusView) => {
    setSourceRemoval({ sourceId: source.id, busy: true, error: null });
    try {
      await deleteStudySource(state.id, source.id);
    } catch {
      setSourceRemoval({
        sourceId: source.id,
        busy: false,
        error: `Could not remove ${source.filename}. Try again.`,
      });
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

  // Cancellation is cooperative, so acknowledge the request before the run settles.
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
    ...state.sources.map((source): ComposerChip => {
      const pending = sourceRemoval?.sourceId === source.id ? sourceRemoval : null;
      if (pending !== null) {
        return {
          id: source.id,
          kind: "confirm",
          label: source.filename,
          icon: FileText,
          tone: pending.error === null ? "default" : "warning",
          prompt: removalPrompt(source),
          busy: pending.busy,
          error: pending.error,
          onConfirm: () => void removeSource(source),
          onCancel: () => setSourceRemoval(null),
        };
      }
      return {
        id: source.id,
        kind: "remove",
        label: sourceLabel(source),
        icon: FileText,
        tone: source.status === "failed" ? "warning" : "default",
        visibility: "quiet",
        onRemove: () => setSourceRemoval({ sourceId: source.id, busy: false, error: null }),
      };
    }),
    ...(pinnedBlock === null
      ? []
      : [
          {
            id: "pinned",
            kind: "remove" as const,
            label: `Referencing: ${pinnedBlock.semantic_label}`,
            icon: Link2,
            onRemove: onClearPinnedBlock,
            visibility: "always" as const,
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
  const lessonOnCanvas = state.blocks.length > 0 || state.topic?.current_item_covered === true;
  const railEmpty =
    state.messages.length === 0 &&
    !showActiveTurn &&
    state.run_error === null &&
    state.action_chips.length === 0;

  // Flex min-content sizing must not let wide messages expand the rail.
  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 min-w-0 flex-1 flex-col bg-bg-elev">
      <div className="relative flex min-h-0 flex-1 flex-col">
        {/* The transcript scroll region must remain keyboard reachable. */}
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
          {state.compaction_markers
            .filter((marker) => marker.after_message_seq === 0)
            .map((marker) => <CompactionMarker key={marker.event_seq} />)}
          {state.messages.map((message) => (
            <Fragment key={message.id}>
              {message.role === "user" ? (
                <article className="ml-auto w-fit max-w-[85%] rounded-xl bg-surface-2 px-4 py-2.5 text-fg">
                  <ChatMarkdown>{message.content}</ChatMarkdown>
                </article>
              ) : (
                <TutorTurn
                  clock={runClock.finish(message.run_id)}
                  content={message.content}
                  steps={activityForRun(state.tool_activity, message.run_id)}
                />
              )}
              {state.compaction_markers
                .filter((marker) => marker.after_message_seq === message.seq)
                .map((marker) => <CompactionMarker key={marker.event_seq} />)}
            </Fragment>
          ))}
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
        <Composer
          autoFocus={!lessonOnCanvas && state.messages.length === 0}
          busy={isSending}
          chips={chips}
          disabled={activeRunId !== null}
          focusSignal={composerFocusSignal}
          error={sendError ?? attachError ?? stopError}
          onAttach={enqueueAttachment}
          multipleAttachments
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

function CompactionMarker() {
  return (
    <p className="flex items-center gap-3 py-1 text-xs text-fg-muted" role="status">
      <span aria-hidden="true" className="h-px flex-1 bg-edge-faint" />
      <span>Earlier conversation summarized.</span>
      <span aria-hidden="true" className="h-px flex-1 bg-edge-faint" />
    </p>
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

// The client clock measures only runs observed by this browser.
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
