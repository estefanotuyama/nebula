import { useEffect, useRef, useState, type PointerEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronRight, FileText } from "lucide-react";

import { Composer, type ComposerChip } from "@/components/Composer";
import { NebulaMark, type MarkMode } from "@/components/NebulaMark";
import { NEW_STUDY_EVENT } from "@/components/Sidebar";
import { createStudy, getLibrary } from "@/lib/api";
import { navigate } from "@/lib/navigation";

const ARRIVAL_KEY = "nebula.arrival";
const GREETING = "What would you like to learn?";
const BOOT_MS = 1900;
const SETTLE_MS = 450;

// The mark assembles on the first visit of the day; every other visit it is simply there.
function claimArrival(): boolean {
  const today = new Date().toDateString();
  if (window.localStorage.getItem(ARRIVAL_KEY) === today) {
    return false;
  }
  window.localStorage.setItem(ARRIVAL_KEY, today);
  return true;
}

// The sidebar's New study asks for focus through history state, because Home may mount a frame later.
function consumeFocusRequest(): boolean {
  const state: unknown = window.history.state;
  if (
    typeof state !== "object" ||
    state === null ||
    !("focusComposer" in state)
  ) {
    return false;
  }
  const rest: Record<string, unknown> = { ...state };
  delete rest.focusComposer;
  window.history.replaceState(Object.keys(rest).length === 0 ? null : rest, "");
  return true;
}

export function HomePage() {
  const [arrival] = useState(claimArrival);
  const [booting, setBooting] = useState(arrival);
  const [aboutToAsk, setAboutToAsk] = useState(false);
  const markRef = useRef<HTMLDivElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [focusSignal, setFocusSignal] = useState<number | undefined>(undefined);
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary });

  const create = useMutation({
    mutationFn: ({
      content,
      source,
    }: {
      content: string;
      source: File | null;
    }) => createStudy(content, source),
    onSuccess: (restore) =>
      navigate(`/studies/${restore.id}`, { bootstrap: restore }),
  });

  useEffect(() => {
    const refocus = () => setFocusSignal((value) => (value ?? 0) + 1);
    if (consumeFocusRequest()) {
      refocus();
    }
    window.addEventListener(NEW_STUDY_EVENT, refocus);
    return () => window.removeEventListener(NEW_STUDY_EVENT, refocus);
  }, []);

  useEffect(() => {
    if (!booting) {
      return;
    }
    const timer = window.setTimeout(() => setBooting(false), BOOT_MS);
    return () => window.clearTimeout(timer);
  }, [booting]);

  // Leaning is written straight to CSS variables so following the cursor never re-renders the page.
  // The mark only leans while the pointer moves; once it rests, the mark glides back to centre.
  const settleTimer = useRef<number | undefined>(undefined);
  const settle = () => {
    window.clearTimeout(settleTimer.current);
    markRef.current?.style.setProperty("--mark-mx", "0");
    markRef.current?.style.setProperty("--mark-my", "0");
  };
  useEffect(() => () => window.clearTimeout(settleTimer.current), []);
  const lean = (event: PointerEvent<HTMLElement>) => {
    const mark = markRef.current;
    if (mark === null) {
      return;
    }
    window.clearTimeout(settleTimer.current);
    settleTimer.current = window.setTimeout(settle, SETTLE_MS);
    const box = mark.getBoundingClientRect();
    const dx = (event.clientX - (box.left + box.width / 2)) / window.innerWidth;
    const dy =
      (event.clientY - (box.top + box.height / 2)) / window.innerHeight;
    mark.style.setProperty("--mark-mx", (dx * 12).toFixed(2));
    mark.style.setProperty("--mark-my", (dy * 12).toFixed(2));
  };
  const markMode: MarkMode = booting
    ? "boot"
    : aboutToAsk
      ? "composing"
      : "still";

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
    <main
      aria-label="Nebula"
      className="flex min-h-full flex-col px-6 text-fg"
      onPointerLeave={settle}
      onPointerMove={lean}
    >
      <div className="mx-auto flex w-full max-w-[37.5rem] flex-1 flex-col justify-center pb-[10dvh]">
        <div className="mb-5 flex justify-center text-fg" ref={markRef}>
          <NebulaMark mode={markMode} size={44} />
        </div>
        <h1 className="serif text-center text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
          {arrival
            ? GREETING.split(" ").map((word, index) => (
                <span
                  className="motion-rise inline-block whitespace-pre"
                  key={index}
                  style={{ animationDelay: `${1150 + index * 70}ms` }}
                >
                  {index === 0 ? word : ` ${word}`}
                </span>
              ))
            : GREETING}
        </h1>
        <div
          className="mt-6"
          onPointerEnter={() => setAboutToAsk(true)}
          onPointerLeave={() => setAboutToAsk(false)}
        >
          <Composer
            busy={create.isPending}
            canSubmitEmpty={file !== null}
            chips={chips}
            error={create.isError ? errorMessage(create.error) : null}
            focusSignal={focusSignal}
            onAttach={setFile}
            onSubmit={submit}
            placeholder="Ask a question or name a topic"
            variant="home"
          />
          {recentStudy === undefined ? null : (
            <button
              aria-label={`Continue: ${recentStudy.title}`}
              className="group mt-3 flex w-full items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-left text-[13px] text-fg transition-colors hover:bg-surface"
              onClick={() => navigate(`/studies/${recentStudy.id}`)}
              type="button"
            >
              <span
                aria-hidden="true"
                className="size-1.5 shrink-0 rounded-full bg-fg"
              />
              <span className="text-fg-muted">Continue</span>
              <span className="min-w-0 flex-1 truncate">
                {recentStudy.title}
              </span>
              <ChevronRight
                aria-hidden="true"
                className="shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5"
                size={14}
              />
            </button>
          )}
        </div>
      </div>
    </main>
  );
}

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "The study could not be created. Try again.";
}
