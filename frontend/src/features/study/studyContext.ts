import { createContext, useContext } from "react";

import type { StudyStreamState } from "@/lib/stream/state";

export type StudyContextValue = {
  state: StudyStreamState;
  resyncError: string | null;
};

export const StudyContext = createContext<StudyContextValue | null>(null);

export function useStudy(): StudyContextValue {
  const context = useContext(StudyContext);
  if (context === null) {
    throw new Error("useStudy must be rendered inside StudyProvider");
  }
  return context;
}
