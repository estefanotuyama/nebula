import { useQuery } from "@tanstack/react-query";

import { getStudyRestore } from "@/lib/api";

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
  });
  const initial = bootstrap ?? restore.data;

  if (restore.isError) {
    return <main aria-label="Study" className="min-h-dvh bg-bg px-6 py-12 text-warning">Study unavailable.</main>;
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
