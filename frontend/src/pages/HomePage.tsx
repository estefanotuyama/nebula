import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { FileText } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { NEW_STUDY_EVENT } from "@/components/Sidebar";
import { createStudy } from "@/lib/api";
import { navigate } from "@/lib/navigation";

export function HomePage() {
  const [file, setFile] = useState<File | null>(null);
  const [focusSignal, setFocusSignal] = useState(0);

  const create = useMutation({
    mutationFn: ({ content, source }: { content: string; source: File | null }) => createStudy(content, source),
    onSuccess: (restore) => navigate(`/studies/${restore.id}`, { bootstrap: restore }),
  });

  useEffect(() => {
    const refocus = () => setFocusSignal((value) => value + 1);
    window.addEventListener(NEW_STUDY_EVENT, refocus);
    return () => window.removeEventListener(NEW_STUDY_EVENT, refocus);
  }, []);

  const chips: ComposerChip[] =
    file === null ? [] : [{ id: "attachment", label: file.name, icon: FileText, onRemove: () => setFile(null) }];

  const submit = async (content: string) => {
    if (content === "" && file === null) {
      return;
    }
    await create.mutateAsync({ content, source: file });
  };

  return (
    <main aria-label="Nebula" className="min-h-full px-6 text-fg">
      <div className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center pb-[10dvh]">
        <h1 className="serif text-center text-[2rem] leading-tight tracking-tight sm:text-4xl">
          What would you like to learn?
        </h1>
        <div className="mt-6">
          <Composer
            autoFocus
            busy={create.isPending}
            canSubmitEmpty={file !== null}
            chips={chips}
            error={create.isError ? errorMessage(create.error) : null}
            focusSignal={focusSignal}
            onAttach={setFile}
            onSubmit={submit}
            placeholder="Ask a question or name a topic"
          />
        </div>
      </div>
    </main>
  );
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The study could not be created. Try again.";
}
