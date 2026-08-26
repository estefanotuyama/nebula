import { useState } from "react";
import { FileText, Link2 } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { ChatMarkdown } from "@/components/Markdown";
import { attachStudySource } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";

import { AwaitingIndicator, ThinkingIndicator, ToolActivityTrace } from "./ToolActivityTrace";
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
};

export function ChatPanel({
  state,
  pinnedBlock,
  onClearPinnedBlock,
  onSendMessage,
  onActionChip,
}: ChatPanelProps) {
  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);

  const attach = async (file: File) => {
    setAttachError(null);
    try {
      await attachStudySource(state.id, file);
    } catch (error) {
      setAttachError(error instanceof Error ? error.message : "The source could not be attached.");
    }
  };

  const send = async (content: string) => {
    if (content === "") {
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
    } catch {
      setSendError("Your message could not be sent. Try again.");
      throw new Error("send failed"); // signals the Composer to keep the drafted text
    } finally {
      setIsSending(false);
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
  const activeRunId = state.active_run?.id ?? null;
  const activeSteps = activityForRun(state.tool_activity, activeRunId);
  const activePartial = state.partial_chat?.run_id === activeRunId ? state.partial_chat : null;
  const activePhase = activePartial?.phase ?? "awaiting";
  const partialText = activePartial?.text ?? "";
  const showActiveTurn =
    activeRunId !== null &&
    !state.messages.some((message) => message.role === "assistant" && message.run_id === activeRunId);

  // min-w-0 on the section is load-bearing: as a flex item it defaults to min-width:auto and so
  // refuses to shrink below its content's min-content width. A code block or table then blows it
  // wider than the rail (measured 665px inside a 504px rail), every message's max-w-% resolves
  // against that wrong width, and <main>'s overflow-hidden clips the result instead of scrolling.
  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 min-w-0 flex-1 flex-col bg-bg-elev">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-6">
        {state.messages.map((message) =>
          message.role === "user" ? (
            <article
              className="ml-auto max-w-[85%] rounded-xl bg-surface-2 px-4 py-2.5 text-fg"
              key={message.id}
            >
              <ChatMarkdown>{message.content}</ChatMarkdown>
            </article>
          ) : (
            <TutorTurn
              key={message.id}
              content={message.content}
              steps={activityForRun(state.tool_activity, message.run_id)}
            />
          ),
        )}
        {!showActiveTurn ? null : (
          <div className="max-w-[92%] space-y-2 text-fg-secondary">
            <ToolActivityTrace steps={activeSteps} active={activePhase === "tool"} />
            {activePhase === "thinking" ? <ThinkingIndicator /> : null}
            {activePhase === "awaiting" && activeSteps.length === 0 && partialText === "" ? (
              <AwaitingIndicator />
            ) : null}
            {partialText === "" ? null : (
              <ChatMarkdown>{partialText}</ChatMarkdown>
            )}
          </div>
        )}
        {state.run_error === null ? null : (
          <div
            className="max-w-[92%] space-y-1 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning"
            role="alert"
          >
            <p>This turn failed. {state.run_error.message}</p>
            <p className="font-mono text-xs text-fg-muted">{state.run_error.code}</p>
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
      <div className="p-3">
        <Composer
          autoFocus={state.messages.length === 0}
          busy={isSending}
          chips={chips}
          error={sendError ?? attachError}
          onAttach={(file) => void attach(file)}
          onSubmit={send}
          placeholder="Ask a question or continue the lesson"
        />
      </div>
    </section>
  );
}

function TutorTurn({ content, steps }: { content: string; steps: ToolActivityStep[] }) {
  return (
    <article className="max-w-[92%] space-y-2 text-fg-secondary">
      <ToolActivityTrace steps={steps} active={false} />
      <ChatMarkdown>{content}</ChatMarkdown>
    </article>
  );
}

function activityForRun(activity: RunToolActivity[], runId: string | null): ToolActivityStep[] {
  if (runId === null) {
    return [];
  }
  return activity.find((item) => item.run_id === runId)?.steps ?? [];
}
