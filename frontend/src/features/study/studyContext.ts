import { createContext, useContext } from "react";

import type { StudyStreamState } from "@/lib/stream/state";

import type {
  CanvasBlock,
  SendMessageCommand,
  SubmitInteractionCommand,
} from "./types";

export type MemoryUndoToast = {
  eventId: number;
  observation: string;
};

export type StudyContextValue = {
  state: StudyStreamState;
  resyncError: string | null;
  pinnedBlock: CanvasBlock | null;
  memoryUndo: MemoryUndoToast | null;
  pinBlock: (blockId: string) => void;
  clearPinnedBlock: () => void;
  sendMessage: (command: SendMessageCommand) => Promise<void>;
  submitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  undoMemory: () => Promise<void>;
};

export const StudyContext = createContext<StudyContextValue | null>(null);

export function useStudy(): StudyContextValue {
  const context = useContext(StudyContext);
  if (context === null) {
    throw new Error("useStudy must be rendered inside StudyProvider");
  }
  return context;
}
