import { createContext, useContext } from "react";

import type { StudyStreamState } from "@/lib/stream/state";

import type {
  AdoptionReceipt,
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
  dismissMemoryUndo: () => void;
  compactionNotice: string | null;
  dismissCompactionNotice: () => void;
  pinBlock: (blockId: string) => void;
  clearPinnedBlock: () => void;
  sendMessage: (command: SendMessageCommand) => Promise<void>;
  submitInteraction: (command: SubmitInteractionCommand) => Promise<void>;
  acceptPlan: (planId: string, version: number) => Promise<AdoptionReceipt>;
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
