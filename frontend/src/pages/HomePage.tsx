import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, FileText } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { NEW_STUDY_EVENT } from "@/components/Sidebar";
import { createStudy, getLibrary } from "@/lib/api";
import { navigate } from "@/lib/navigation";

export function HomePage() {
  const [file, setFile] = useState<File | null>(null);
  const [focusSignal, setFocusSignal] = useState<number | undefined>(undefined);
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary });

  const create = useMutation({
    mutationFn: ({ content, source }: { content: string; source: File | null }) => createStudy(content, source),
    onSuccess: (restore) => navigate(`/studies/${restore.id}`, { bootstrap: restore }),
  });

  useEffect(() => {
    const refocus = () => setFocusSignal((value) => (value ?? 0) + 1);
    window.addEventListener(NEW_STUDY_EVENT, refocus);
    return () => window.removeEventListener(NEW_STUDY_EVENT, refocus);
  }, []);

  const recentStudy = [...(library.data?.studies ?? [])].sort((left, right) =>
    left.last_activity_at < right.last_activity_at ? 1 : -1,
  )[0];

  const chips: ComposerChip[] =
    file === null
      ? []
      : [
          {
            id: "attachment",
            kind: "remove",
            label: file.name,
            icon: FileText,
            onRemove: () => setFile(null),
            visibility: "always",
          },
        ];

  const submit = async (content: string) => {
    if (content === "" && file === null) {
      return;
    }
    await create.mutateAsync({ content, source: file });
    setFile(null);
  };

  return (
    <main aria-label="Nebula" className="min-h-full px-6 text-fg">
      <div className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center pb-[10dvh]">
        <h1 className="serif text-center text-[2rem] leading-tight tracking-tight sm:text-4xl">
          What would you like to learn?
        </h1>
        <div className="mt-6">
          <Composer
            busy={create.isPending}
            canSubmitEmpty={file !== null}
            chips={chips}
            error={create.isError ? errorMessage(create.error) : null}
            focusSignal={focusSignal}
            onAttach={setFile}
            onSubmit={submit}
            placeholder="Ask a question or name a topic"
          />
          {recentStudy === undefined ? null : (
            <button
              aria-label={`Continue: ${recentStudy.title}`}
              className="mx-auto mt-4 flex max-w-full items-center gap-2 text-[13px] text-fg-muted transition-colors hover:text-fg"
              onClick={() => navigate(`/studies/${recentStudy.id}`)}
              type="button"
            >
              <span className="text-fg-faint">Continue</span>
              <span className="truncate">{recentStudy.title}</span>
              <ArrowRight aria-hidden="true" className="shrink-0" size={14} />
            </button>
          )}
        </div>
      </div>
    </main>
  );
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The study could not be created. Try again.";
}
