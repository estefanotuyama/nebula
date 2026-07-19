import type { StudyStreamState } from "@/lib/stream/state";

type ChatPanelProps = {
  state: StudyStreamState;
};

export function ChatPanel({ state }: ChatPanelProps) {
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
      </div>
    </section>
  );
}
