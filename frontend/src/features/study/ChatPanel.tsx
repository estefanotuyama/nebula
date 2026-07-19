import { useState, type FormEvent } from "react";

import type { StudyStreamState } from "@/lib/stream/state";

import type { ActionChipView, CanvasBlock, SendMessageCommand } from "./types";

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
  const [content, setContent] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const message = content.trim();
    if (!message || isSending) {
      return;
    }
    setIsSending(true);
    setSendError(null);
    try {
      await onSendMessage({
        content: message,
        pinned_block_id: pinnedBlock?.id ?? null,
        client_message_id: crypto.randomUUID(),
      });
      setContent("");
    } catch {
      setSendError("Your message could not be sent. Try again.");
    } finally {
      setIsSending(false);
    }
  };

  return (
    <section aria-label="Tutor conversation" className="flex min-h-0 flex-1 flex-col bg-bg-elev">
      <div className="border-b border-edge px-6 py-4">
        <p className="text-xs font-medium tracking-[0.18em] text-fg-muted uppercase">Tutor</p>
        <h1 className="mt-1 font-heading text-2xl text-fg">{state.title}</h1>
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-6">
        {state.messages.map((message) => (
          <article
            className={message.role === "user" ? "ml-auto max-w-[85%] rounded-lg bg-surface-2 px-4 py-3 text-fg" : "max-w-[90%] text-fg-secondary"}
            key={message.id}
          >
            <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
          </article>
        ))}
        {state.partial_chat === null ? null : (
          <article className="max-w-[90%] text-fg-secondary">
            <p className="whitespace-pre-wrap leading-relaxed">{state.partial_chat.text}</p>
          </article>
        )}
        {state.active_run !== null && state.partial_chat === null ? (
          <p className="text-sm text-fg-muted">The Tutor is thinking…</p>
        ) : null}
        {state.action_chips.map((chip) => (
          <button
            className="rounded-md border border-brand-line bg-brand-soft px-3 py-2 text-sm font-medium text-brand hover:bg-surface-2"
            key={`${chip.kind}-${chip.target_id}`}
            onClick={() => void onActionChip(chip)}
            type="button"
          >
            {chip.label}
          </button>
        ))}
      </div>
      <form className="border-t border-edge p-4" onSubmit={submit}>
        {pinnedBlock === null ? null : (
          <div className="mb-3 flex items-center justify-between gap-3 rounded-md bg-brand-soft px-3 py-2 text-sm text-fg-secondary">
            <span>Referencing: {pinnedBlock.semantic_label}</span>
            <button
              aria-label="Remove block reference"
              className="text-fg-muted hover:text-fg"
              onClick={onClearPinnedBlock}
              type="button"
            >
              Remove
            </button>
          </div>
        )}
        {sendError === null ? null : <p role="alert" className="mb-2 text-sm text-warning">{sendError}</p>}
        <label className="sr-only" htmlFor="study-message">Message the Tutor</label>
        <textarea
          autoFocus={state.messages.length === 0}
          className="min-h-20 w-full resize-y rounded-md border border-edge bg-bg px-3 py-2 text-fg outline-none placeholder:text-fg-muted focus:border-brand-line"
          disabled={isSending}
          id="study-message"
          onChange={(event) => setContent(event.target.value)}
          placeholder="Ask a question or continue the lesson…"
          value={content}
        />
        <div className="mt-2 flex justify-end">
          <button
            className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-brand-fg disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isSending || !content.trim()}
            type="submit"
          >
            {isSending ? "Sending…" : "Send"}
          </button>
        </div>
      </form>
    </section>
  );
}
