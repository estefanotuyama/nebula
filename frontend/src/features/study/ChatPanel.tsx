import { useState } from "react";
import { FileText, Link2 } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { attachStudySource } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";

import type { ActionChipView, CanvasBlock, SendMessageCommand, SourceStatusView } from "./types";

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

  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 flex-1 flex-col bg-bg-elev">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-6">
        {state.messages.map((message) => (
          <article
            className={
              message.role === "user"
                ? "ml-auto max-w-[85%] rounded-xl bg-surface-2 px-4 py-2.5 text-fg"
                : "max-w-[92%] text-fg-secondary"
            }
            key={message.id}
          >
            <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
          </article>
        ))}
        {state.partial_chat === null ? null : (
          <article className="max-w-[92%] text-fg-secondary">
            <p className="whitespace-pre-wrap leading-relaxed">{state.partial_chat.text}</p>
          </article>
        )}
        {state.active_run !== null && state.partial_chat === null ? (
          <p className="animate-pulse text-[13px] text-fg-muted">Thinking…</p>
        ) : null}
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
