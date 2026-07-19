import { useRef, useState, type FormEvent } from "react";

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

function sourceChipClass(status: SourceStatusView["status"]): string {
  if (status === "ready") {
    return "border-brand-line bg-brand-soft text-brand";
  }
  if (status === "failed") {
    return "border-edge bg-surface text-warning";
  }
  return "border-edge bg-surface text-fg-muted";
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
  const [content, setContent] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [isAttaching, setIsAttaching] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const attach = async (file: File | undefined) => {
    if (fileInput.current) {
      fileInput.current.value = "";
    }
    if (!file || isAttaching) {
      return;
    }
    setIsAttaching(true);
    setAttachError(null);
    try {
      await attachStudySource(state.id, file);
    } catch (error) {
      setAttachError(error instanceof Error ? error.message : "The source could not be attached.");
    } finally {
      setIsAttaching(false);
    }
  };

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
      {state.sources.length === 0 ? null : (
        <ul aria-label="Attached sources" className="flex flex-wrap gap-2 border-t border-edge px-4 pt-3">
          {state.sources.map((source) => (
            <li
              className={`rounded-full border px-3 py-1 text-xs ${sourceChipClass(source.status)}`}
              key={source.id}
            >
              {sourceLabel(source)}
            </li>
          ))}
        </ul>
      )}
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
        {attachError === null ? null : <p role="alert" className="mb-2 text-sm text-warning">{attachError}</p>}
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
        <div className="mt-2 flex items-center justify-between">
          <input
            accept=".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation"
            aria-label="Attach a slide deck or PDF"
            className="hidden"
            onChange={(event) => void attach(event.target.files?.[0])}
            ref={fileInput}
            type="file"
          />
          <button
            aria-label="Attach a source"
            className="rounded-md border border-edge px-3 py-2 text-sm text-fg-muted hover:text-fg disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isAttaching}
            onClick={() => fileInput.current?.click()}
            type="button"
          >
            {isAttaching ? "Attaching…" : "Attach source"}
          </button>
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
