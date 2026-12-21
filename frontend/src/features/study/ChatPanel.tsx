import { Fragment, useEffect, useId, useRef, useState } from "react";
import { ChevronRight, CornerDownRight, FileText, Link2 } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { ChatMarkdown } from "@/components/Markdown";
import { attachStudySource, cancelRun, deleteStudySource, isRetriableFailure } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";
import { useFollowLatest } from "@/lib/useFollowLatest";
import { cn } from "@/lib/utils";

import { JumpToLatest } from "./JumpToLatest";
import { RunTrace } from "./RunTrace";
import type {
  ActionChipView,
  CanvasBlock,
  RunToolActivity,
  SendMessageCommand,
  SourceStatusView,
  StudyMessage,
  ToolActivityStep,
} from "./types";

const USER_BUBBLE =
  "ml-auto w-fit max-w-[85%] rounded-sheet bg-surface px-3.5 py-2.5 leading-normal text-fg ring-1 ring-edge-faint";

function sourceLabel(source: SourceStatusView): string {
  switch (source.status) {
    case "uploaded":
    case "parsing":
      return `Preparing ${source.filename}…`;
    case "ready":
      return source.page_count === null
        ? source.filename
        : `${source.filename} · ${source.page_count} pages`;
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

type PendingAttachment = {
  key: string;
  filename: string;
  sourceId: string | null;
  failed: boolean;
};

type PendingMessage = {
  content: string;
  reference: CanvasBlock | null;
  afterCount: number;
  // The lift finished, so the confirmed copy can take over without a snap.
  landed: boolean;
};

type ChatPanelProps = {
  state: StudyStreamState;
  pinnedBlock: CanvasBlock | null;
  onClearPinnedBlock: () => void;
  onSendMessage: (command: SendMessageCommand) => Promise<void>;
  onActionChip: (chip: ActionChipView) => Promise<void>;
  onRevealBlock: (blockId: string) => void;
  composerFocusSignal?: number;
};

export function ChatPanel({
  state,
  pinnedBlock,
  onClearPinnedBlock,
  onSendMessage,
  onActionChip,
  onRevealBlock,
  composerFocusSignal,
}: ChatPanelProps) {
  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [pendingAttachments, setPendingAttachments] = useState<
    PendingAttachment[]
  >([]);
  const [sourceRemoval, setSourceRemoval] = useState<SourceRemoval | null>(
    null,
  );
  const [stoppingRunId, setStoppingRunId] = useState<string | null>(null);
  const [stopError, setStopError] = useState<string | null>(null);
  const [pendingChip, setPendingChip] = useState<string | null>(null);
  const [chipError, setChipError] = useState<string | null>(null);
  const [pendingMessage, setPendingMessage] = useState<PendingMessage | null>(null);
  // The run this panel saw live; only its turn marks settling, never restored history.
  const [liveRunId, setLiveRunId] = useState<string | null>(null);
  // Chips present at load are history; chips that arrive after a turn animate in.
  const [chipsFromLoad, setChipsFromLoad] = useState(state.action_chips.length > 0);
  const pendingChipRef = useRef(false);
  const attachmentQueue = useRef(Promise.resolve());
  const pendingRef = useRef<PendingAttachment[]>([]);
  const sendingRef = useRef(false);
  const retryRef = useRef<{ signature: string; id: string } | null>(null);
  const runClock = useRunClocks();
  const activeRunId = state.active_run?.id ?? null;
  // A background report never holds the composer: a message sent meanwhile replaces it.
  const turnRunId = state.active_run?.trigger === "work_settled" ? null : activeRunId;
  const transcriptRef = useRef<HTMLDivElement>(null);
  const follow = useFollowLatest(
    transcriptRef,
    true,
    "",
    undefined,
    // An answer grows down from the learner's message; following its end would move what they read.
    state.active_run?.trigger === "message",
  );
  const nextLabelId = useId();

  if (activeRunId !== null && activeRunId !== liveRunId) {
    setLiveRunId(activeRunId);
  }
  if (chipsFromLoad && state.action_chips.length === 0) {
    setChipsFromLoad(false);
  }

  const updatePending = (
    update: (items: PendingAttachment[]) => PendingAttachment[],
  ) => {
    pendingRef.current = update(pendingRef.current);
    setPendingAttachments(pendingRef.current);
  };

  const enqueueAttachment = (file: File) => {
    const key = crypto.randomUUID();
    updatePending((items) => [
      ...items,
      { key, filename: file.name, sourceId: null, failed: false },
    ]);
    setAttachError(null);
    attachmentQueue.current = attachmentQueue.current.then(async () => {
      try {
        const receipt = await attachStudySource(state.id, file);
        updatePending((items) =>
          items.map((item) =>
            item.key === key ? { ...item, sourceId: receipt.source_id } : item,
          ),
        );
      } catch (error) {
        updatePending((items) =>
          items.map((item) =>
            item.key === key ? { ...item, failed: true } : item,
          ),
        );
        setAttachError(
          error instanceof Error
            ? error.message
            : "The source could not be attached.",
        );
      }
    });
  };

  // Fallback for when no lift animation runs, so the pending bubble never sticks.
  useEffect(() => {
    if (pendingMessage === null || pendingMessage.landed) return;
    const timer = setTimeout(() => setPendingMessage((pending) => pending && { ...pending, landed: true }), 700);
    return () => clearTimeout(timer);
  }, [pendingMessage]);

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
    if (content === "" || turnRunId !== null) {
      return;
    }
    if (sendingRef.current) {
      throw new Error("send already pending");
    }
    sendingRef.current = true;
    setIsSending(true);
    setSendError(null);
    // Sending always returns the learner to the live end of the conversation.
    follow.jumpToLatest();
    setPendingMessage({ content, reference: pinnedBlock, afterCount: state.messages.length, landed: false });
    const selectedKeys = new Set(pendingRef.current.map((item) => item.key));
    const queuedUploads = attachmentQueue.current;
    let uploadFailed = false;
    try {
      await queuedUploads;
      const selected = pendingRef.current.filter((item) =>
        selectedKeys.has(item.key),
      );
      if (selected.some((item) => item.failed || item.sourceId === null)) {
        setSendError(
          "An attachment could not be uploaded. Remove it and try again.",
        );
        uploadFailed = true;
        throw new Error("attachment upload failed");
      }
      const sourceIds = selected.flatMap((item) =>
        item.sourceId === null ? [] : [item.sourceId],
      );
      const signature = JSON.stringify([
        content,
        pinnedBlock?.id ?? null,
        sourceIds,
      ]);
      if (retryRef.current?.signature !== signature) {
        retryRef.current = { signature, id: crypto.randomUUID() };
      }
      await onSendMessage({
        content,
        pinned_block_id: pinnedBlock?.id ?? null,
        source_ids: sourceIds,
        client_message_id: retryRef.current.id,
      });
      updatePending((items) =>
        items.filter((item) => !selectedKeys.has(item.key)),
      );
      retryRef.current = null;
    } catch (error) {
      setPendingMessage(null);
      if (!uploadFailed) {
        setSendError(
          isRetriableFailure(error)
            ? "Your message could not be sent. Try again."
            : "Your message could not be sent. Try rewriting it.",
        );
      }
      throw new Error("send failed"); // signals the Composer to keep the drafted text
    } finally {
      sendingRef.current = false;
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

  const activateChip = async (chip: ActionChipView) => {
    if (pendingChipRef.current) return;
    pendingChipRef.current = true;
    setPendingChip(`${chip.kind}-${chip.target_id}`);
    setChipError(null);
    try {
      await onActionChip(chip);
    } catch {
      setChipError("The lesson could not be started. Try again.");
    } finally {
      pendingChipRef.current = false;
      setPendingChip(null);
    }
  };

  const chips: ComposerChip[] = [
    ...pendingAttachments.map((attachment): ComposerChip => ({
      id: attachment.key,
      kind: "remove",
      label: attachment.failed
        ? `${attachment.filename} could not be uploaded`
        : attachment.sourceId === null
          ? `Uploading ${attachment.filename}…`
          : attachment.filename,
      icon: FileText,
      tone: attachment.failed ? "warning" : "default",
      visibility: "always",
      onRemove: () =>
        updatePending((items) =>
          items.filter((item) => item.key !== attachment.key),
        ),
    })),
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
  const pendingEcho =
    pendingMessage === null
      ? undefined
      : state.messages
          .slice(pendingMessage.afterCount)
          .find((message) => message.role === "user" && message.content === pendingMessage.content);
  if (pendingMessage?.landed && pendingEcho !== undefined) {
    setPendingMessage(null);
  }
  const showPendingMessage = pendingMessage !== null;
  const firstUserMessageId = state.messages.find((message) => message.role === "user")?.id;
  const railEmpty =
    state.messages.length === 0 &&
    !showPendingMessage &&
    !showActiveTurn &&
    state.run_error === null &&
    state.action_chips.length === 0;

  // A turn opens with the learner's message and holds everything the tutor adds until the next one.
  const turns: StudyMessage[][] = [];
  for (const message of state.messages) {
    // The confirmed copy stays hidden while its pending bubble finishes lifting.
    if (message === pendingEcho) {
      continue;
    }
    if (message.role === "user" || turns.length === 0) {
      turns.push([message]);
    } else {
      turns[turns.length - 1]?.push(message);
    }
  }
  if (!railEmpty && (showPendingMessage || turns.length === 0)) {
    turns.push([]);
  }
  const turnEnd = (
    <>
      {!showPendingMessage ? null : (
        <article
          className={cn(USER_BUBBLE, "motion-lift")}
          onAnimationEnd={(event) => {
            if (event.target === event.currentTarget) {
              setPendingMessage((pending) => pending && { ...pending, landed: true });
            }
          }}
        >
          <MessageReference block={pendingMessage.reference} onReveal={onRevealBlock} />
          <ChatMarkdown>{pendingMessage.content}</ChatMarkdown>
        </article>
      )}
      {!showActiveTurn ? null : (
        <div className="max-w-[92%] space-y-2 leading-relaxed text-fg-secondary">
          {/* A finished turn without steps has no trace, so its answer takes the trace's place at once. */}
          {partialText !== "" && activeSteps.length === 0 ? null : (
            <RunTrace
              endedMs={activeClock?.ended ?? null}
              failure={null}
              phase={activePhase}
              startedMs={activeClock?.started ?? null}
              steps={activeSteps}
            />
          )}
          {partialText === "" ? null : (
            // The first words wait out the steps folding above them, so they never move.
            <div className={cn(activeSteps.length > 1 && "motion-after-fold")}>
              <ChatMarkdown streaming>{partialText}</ChatMarkdown>
            </div>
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
      {state.action_chips.length === 0 ? null : (
        <div
          aria-labelledby={nextLabelId}
          className={cn("border-t border-edge pt-3", !chipsFromLoad && "motion-rise")}
          role="group"
        >
          <p
            className="mb-1 text-[11px] font-medium tracking-[0.14em] text-fg-faint uppercase"
            id={nextLabelId}
          >
            Next
          </p>
          {state.action_chips.map((chip) => {
            const starting = pendingChip === `${chip.kind}-${chip.target_id}`;
            return (
              <button
                aria-busy={starting}
                className="group flex min-h-10 w-full items-center gap-2.5 rounded-md bg-transparent px-2 py-2 text-left text-sm text-fg transition-colors hover:bg-surface disabled:cursor-not-allowed disabled:opacity-60"
                disabled={pendingChip !== null}
                key={`${chip.kind}-${chip.target_id}`}
                onClick={() => void activateChip(chip)}
                type="button"
              >
                <CornerDownRight aria-hidden="true" className="shrink-0 text-fg-muted" size={16} />
                <span className="min-w-0 flex-1">
                  {starting && chip.kind === "start_first_lesson" ? "Starting…" : chip.label}
                </span>
                <ChevronRight
                  aria-hidden="true"
                  className="shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5"
                  size={14}
                />
              </button>
            );
          })}
        </div>
      )}
      {chipError === null ? null : <p className="text-sm text-warning" role="alert">{chipError}</p>}
    </>
  );

  // Flex min-content sizing must not let wide messages expand the rail.
  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 min-w-0 flex-1 flex-col bg-bg-elev">
      <div className="relative flex min-h-0 flex-1 flex-col">
        {/* The transcript scroll region must remain keyboard reachable. */}
        <div
          className="min-h-0 flex-1 space-y-6 overflow-y-auto px-5 py-6 [container-type:size]"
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
          {turns.map((messages, index) => (
            // The last turn is at least a screen tall: a sent message rises to the top and its
            // answer fills the room below, so nothing moves while it is read.
            <div className={cn("space-y-4", index === turns.length - 1 && "min-h-[100cqh]")} key={index}>
              {messages.map((message) => (
                  <Fragment key={message.id}>
                    {message.role === "user" ? (
                      <article
                        className={cn(
                          USER_BUBBLE,
                          // Home's typed text morphs into this bubble on the route change.
                          message.id === firstUserMessageId && "[view-transition-name:first-message]",
                        )}
                      >
                        <MessageReference
                          block={state.blocks.find((block) => block.id === message.pinned_block_id)}
                          onReveal={onRevealBlock}
                        />
                        <ChatMarkdown>{message.content}</ChatMarkdown>
                        {(message.attachments ?? []).length === 0 ? null : (
                          <ul
                            aria-label="Message attachments"
                            className="mt-2 flex flex-wrap gap-1.5"
                          >
                            {message.attachments?.map((attachment) => (
                              <li
                                className="flex items-center gap-1 rounded-full border border-edge px-2 py-0.5 text-xs text-fg-muted"
                                key={attachment.id}
                              >
                                <FileText aria-hidden="true" size={12} />
                                <span className="max-w-44 truncate">
                                  {attachment.filename}
                                </span>
                                {attachment.removed ? <span>· Removed</span> : null}
                              </li>
                            ))}
                          </ul>
                        )}
                      </article>
                    ) : (
                      <TutorTurn
                        clock={runClock.finish(message.run_id)}
                        content={message.content}
                        justSettled={message.run_id !== null && message.run_id === liveRunId}
                        steps={activityForRun(state.tool_activity, message.run_id)}
                      />
                    )}
                    {state.compaction_markers
                      .filter((marker) => marker.after_message_seq === message.seq)
                      .map((marker) => <CompactionMarker key={marker.event_seq} />)}
                  </Fragment>
              ))}
              {index === turns.length - 1 ? turnEnd : null}
            </div>
          ))}
        </div>
        <JumpToLatest onClick={follow.jumpToLatest} show={follow.hasNewBelow} />
      </div>
      <div className="p-3">
        {state.sources.length === 0 ? null : (
          <details className="mb-2 text-xs text-fg-muted">
            <summary className="w-fit cursor-pointer rounded-md px-1 py-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fg-faint">
              Sources available ({state.sources.length})
            </summary>
            <ul className="mt-1 space-y-1 px-1">
              {state.sources.map((source) => (
                <li className="group flex items-center gap-2" key={source.id}>
                  <FileText aria-hidden="true" className="shrink-0" size={12} />
                  {sourceRemoval?.sourceId === source.id ? (
                    <>
                      <span className="min-w-0 flex-1">
                        {removalPrompt(source)}
                      </span>
                      {sourceRemoval.error === null ? null : (
                        <span role="alert">{sourceRemoval.error}</span>
                      )}
                      <button
                        aria-label={`Confirm removal of ${source.filename}`}
                        disabled={sourceRemoval.busy}
                        onClick={() => void removeSource(source)}
                        type="button"
                      >
                        Confirm
                      </button>
                      <button
                        aria-label={`Cancel removal of ${source.filename}`}
                        disabled={sourceRemoval.busy}
                        onClick={() => setSourceRemoval(null)}
                        type="button"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <>
                      <span className="min-w-0 flex-1 truncate">
                        {sourceLabel(source)}
                      </span>
                      <button
                        aria-label={`Remove ${sourceLabel(source)}`}
                        className="rounded-md px-1 opacity-0 group-hover:opacity-100 hover:text-fg focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fg-faint [@media(pointer:coarse)]:opacity-100"
                        onClick={() =>
                          setSourceRemoval({
                            sourceId: source.id,
                            busy: false,
                            error: null,
                          })
                        }
                        type="button"
                      >
                        Remove
                      </button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </details>
        )}
        <Composer
          autoFocus={!lessonOnCanvas && state.messages.length === 0}
          busy={isSending}
          chips={chips}
          disabled={turnRunId !== null}
          focusSignal={composerFocusSignal}
          error={sendError ?? attachError ?? stopError}
          onAttach={enqueueAttachment}
          multipleAttachments
          onStop={turnRunId === null ? undefined : () => void stop()}
          onSubmit={send}
          optimistic
          placeholder={
            turnRunId === null
              ? "Ask a question or continue the lesson"
              : "Wait for the tutor to finish this turn"
          }
          stopping={stoppingRunId !== null && stoppingRunId === activeRunId}
        />
      </div>
    </section>
  );
}

function referenceText(block: CanvasBlock): string {
  // A label is cut to length on the server, and a formula's label is its LaTeX source.
  if (typeof block.payload.question === "string") {
    return block.payload.question;
  }
  return block.type === "formula" ? "Formula" : block.semantic_label;
}

/** The canvas block a learner's message is about, quoted above it. */
function MessageReference({
  block,
  onReveal,
}: {
  block: CanvasBlock | null | undefined;
  onReveal: (blockId: string) => void;
}) {
  if (block === null || block === undefined) {
    return null;
  }
  const text = referenceText(block);
  return (
    <button
      aria-label={`Show on canvas: ${text}`}
      className="mb-2 flex w-full items-start gap-2 border-l-2 border-edge-strong bg-transparent pl-2.5 text-left text-[13px] leading-snug text-fg-muted transition-colors hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      onClick={() => onReveal(block.id)}
      type="button"
    >
      <span className="line-clamp-2 min-w-0">{text}</span>
    </button>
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
  justSettled,
  steps,
}: {
  clock: RunClock | null;
  content: string;
  justSettled: boolean;
  steps: ToolActivityStep[];
}) {
  return (
    <article className="max-w-[92%] space-y-2 leading-relaxed text-fg-secondary">
      <RunTrace
        endedMs={clock?.ended ?? null}
        failure={null}
        justSettled={justSettled}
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
