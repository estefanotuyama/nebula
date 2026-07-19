import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { createStudy, getLibrary } from "@/lib/api";
import { navigate } from "@/lib/navigation";

export function HomePage() {
  const [message, setMessage] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary });
  const create = useMutation({
    mutationFn: ({ content, source }: { content: string; source: File | null }) =>
      createStudy(content, source),
    onSuccess: (restore) => navigate(`/studies/${restore.id}`, { bootstrap: restore }),
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const content = message.trim();
    if (content !== "" || file !== null) {
      create.mutate({ content, source: file });
    }
  };

  return (
    <main aria-label="Nebula" className="min-h-dvh bg-bg px-6 py-16 text-fg">
      <section className="mx-auto flex min-h-[50dvh] max-w-3xl flex-col justify-center">
        <p className="text-sm font-medium tracking-[0.18em] text-brand uppercase">Nebula</p>
        <h1 className="mt-4 font-heading text-5xl tracking-tight">What would you like to understand?</h1>
        <form className="mt-8 flex gap-3" onSubmit={submit}>
          <input
            aria-label="What do you want to learn?"
            className="min-w-0 flex-1 rounded-lg border border-edge bg-surface px-4 py-3 text-fg outline-none placeholder:text-fg-muted focus:border-brand"
            onChange={(event) => setMessage(event.target.value)}
            placeholder="Ask a question or name a topic"
            value={message}
          />
          <input
            accept=".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation"
            aria-label="Attach a slide deck or PDF"
            className="hidden"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            ref={fileInput}
            type="file"
          />
          <button
            aria-label="Attach a source"
            className="rounded-lg border border-edge px-4 text-fg-muted hover:text-fg"
            onClick={() => fileInput.current?.click()}
            type="button"
          >
            +
          </button>
          <button
            className="rounded-lg bg-brand px-5 py-3 font-medium text-bg-deep disabled:cursor-not-allowed disabled:opacity-50"
            disabled={create.isPending || (message.trim() === "" && file === null)}
            type="submit"
          >
            Begin
          </button>
        </form>
        {file === null ? null : (
          <p className="mt-3 flex items-center gap-2 text-sm text-fg-muted">
            <span>Attached: {file.name}</span>
            <button
              aria-label="Remove attached source"
              className="text-fg-muted hover:text-fg"
              onClick={() => {
                setFile(null);
                if (fileInput.current) {
                  fileInput.current.value = "";
                }
              }}
              type="button"
            >
              ×
            </button>
          </p>
        )}
        {create.error === null ? null : <p role="alert" className="mt-3 text-sm text-warning">{create.error instanceof Error ? create.error.message : "Couldn’t create the study. Please try again."}</p>}
      </section>

      <section aria-labelledby="library-heading" className="mx-auto max-w-3xl">
        <h2 className="font-heading text-2xl" id="library-heading">Your library</h2>
        {library.isLoading ? <p className="mt-4 text-fg-muted">Loading your studies…</p> : null}
        {library.isError ? <p className="mt-4 text-warning">Your library is unavailable right now.</p> : null}
        {library.data === undefined ? null : (
          <div className="mt-4 space-y-6">
            {library.data.topics.length === 0 ? null : (
              <div>
                <h3 className="text-sm font-medium text-fg-muted">Topics</h3>
                <ul className="mt-2 space-y-2">
                  {library.data.topics.map((topic) => (
                    <li key={topic.id}>
                      <button
                        className="w-full rounded-lg bg-surface px-4 py-3 text-left transition-colors hover:bg-surface-2"
                        onClick={() => navigate(`/topics/${topic.id}`)}
                        type="button"
                      >
                        <p>{topic.name}</p>
                        <p className="mt-1 text-sm text-fg-muted">{topic.goal}</p>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div>
              <h3 className="text-sm font-medium text-fg-muted">Studies</h3>
              {library.data.studies.length === 0 ? (
                <p className="mt-2 text-fg-muted">Your first study will appear here.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {library.data.studies.map((study) => (
                    <li key={study.id}>
                      <button
                        className="w-full rounded-lg bg-surface px-4 py-3 text-left transition-colors hover:bg-surface-2"
                        onClick={() => navigate(`/studies/${study.id}`)}
                        type="button"
                      >
                        <p>{study.title}</p>
                        <p className="mt-1 text-sm text-fg-muted">Last active {new Date(study.last_activity_at).toLocaleDateString()}</p>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
