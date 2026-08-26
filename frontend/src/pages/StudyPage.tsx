import { useQuery } from "@tanstack/react-query";

import { getStudyRestore, isRetriableFailure } from "@/lib/api";
import { navigate } from "@/lib/navigation";

import { StudyProvider } from "@/features/study/StudyProvider";
import { StudyLoadingShell, StudyShell } from "@/features/study/StudyShell";
import type { StudyRestore } from "@/features/study/types";

type StudyPageProps = {
  studyId: string;
};

export function StudyPage({ studyId }: StudyPageProps) {
  const bootstrap = bootstrapFor(studyId);
  const restore = useQuery({
    queryKey: ["study", studyId],
    queryFn: () => getStudyRestore(studyId),
    enabled: bootstrap === null,
    retry: (failureCount, error) => isRetriableFailure(error) && failureCount < 3,
  });
  const initial = bootstrap ?? restore.data;

  if (restore.isError) {
    // A deleted study 404s here, and this route never docks the sidebar, so the way out has to be
    // on the page itself.
    return (
      <main
        aria-label="Study"
        className="flex h-dvh flex-col items-center justify-center gap-4 bg-bg px-6 text-center"
      >
        <p className="text-sm text-warning">
          This study could not be opened. It may have been deleted.
        </p>
        <button
          className="rounded-md border border-edge px-3 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => navigate("/")}
          type="button"
        >
          Back to home
        </button>
      </main>
    );
  }
  if (initial === undefined) {
    return <StudyLoadingShell />;
  }
  return (
    <StudyProvider initial={initial} key={initial.id}>
      <StudyShell />
    </StudyProvider>
  );
}

function bootstrapFor(studyId: string): StudyRestore | null {
  const state: unknown = window.history.state;
  if (!isRecord(state) || !isRecord(state.bootstrap) || state.bootstrap.id !== studyId) {
    return null;
  }
  return state.bootstrap as StudyRestore;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
