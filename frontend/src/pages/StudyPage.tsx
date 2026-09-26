import { useCallback, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { getStudyRestore, HttpError, isRetriableFailure } from "@/lib/api";

import { StudyProvider } from "@/features/study/StudyProvider";
import { StudyLoadingShell, StudyRestoreError, StudyShell, StudyUnavailable } from "@/features/study/StudyShell";
import type { StudyRestore } from "@/features/study/types";

type StudyPageProps = {
  studyId: string;
};

export function StudyPage({ studyId }: StudyPageProps) {
  const [bootstrap] = useState(() => bootstrapFor(studyId));
  const [gone, setGone] = useState(false);
  const markGone = useCallback(() => setGone(true), []);
  useEffect(clearBootstrap, [studyId]);
  const restore = useQuery({
    queryKey: ["study", studyId],
    queryFn: () => getStudyRestore(studyId),
    enabled: bootstrap === null,
    retry: (failureCount, error) => isRetriableFailure(error) && failureCount < 3,
  });
  const initial = bootstrap ?? restore.data;

  if (gone || (restore.isError && restore.error instanceof HttpError && restore.error.status === 404)) {
    return <StudyUnavailable />;
  }
  if (restore.isError && initial === undefined) {
    return <StudyRestoreError onRetry={() => void restore.refetch()} retrying={restore.isFetching} />;
  }
  if (initial === undefined) {
    return <StudyLoadingShell />;
  }
  return (
    <StudyProvider initial={initial} key={initial.id} onStudyGone={markGone}>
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

// Creation snapshots are single-use navigation state; later mounts restore from the server.
function clearBootstrap(): void {
  const state: unknown = window.history.state;
  if (!isRecord(state) || state.bootstrap === undefined) {
    return;
  }
  const remaining = { ...state };
  delete remaining.bootstrap;
  window.history.replaceState(remaining, "", window.location.href);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
