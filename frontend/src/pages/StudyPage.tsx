import { useCallback, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { getStudyRestore, isRetriableFailure } from "@/lib/api";

import { StudyProvider } from "@/features/study/StudyProvider";
import { StudyLoadingShell, StudyShell, StudyUnavailable } from "@/features/study/StudyShell";
import type { StudyRestore } from "@/features/study/types";

type StudyPageProps = {
  studyId: string;
};

export function StudyPage({ studyId }: StudyPageProps) {
  // The snapshot is read once per mount, and App keys this page on the study id, so a later render
  // never loses it to the clear below.
  const [bootstrap] = useState(() => bootstrapFor(studyId));
  // A study can also go missing under an open page. The flag is per mount, and App keys this page on
  // the study id, so it can never outlive the study it was raised for.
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

  if (restore.isError || gone) {
    return <StudyUnavailable />;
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

/**
 * A creation snapshot is true for exactly the navigation that carried it: it is minted before the
 * first run emits anything, so it claims a running run over an empty canvas. History state outlives
 * the page, so leaving it in place makes every later load of that entry replay the claim -- and a
 * study deleted in between renders as one still thinking, indefinitely, with its 404 never fetched.
 * Consuming it here costs the reload a request and makes the snapshot single-use, which it is.
 */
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
