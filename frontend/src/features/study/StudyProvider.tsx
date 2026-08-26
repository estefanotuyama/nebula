import { useCallback, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  acceptPlan as acceptPlanRequest,
  getStudyRestore,
  HttpError,
  sendStudyMessage,
  submitStudyInteraction,
  undoMemoryEvent,
} from "@/lib/api";
import { type StreamResetReason } from "@/lib/stream/client";
import { type StudyStreamEvent } from "@/lib/stream/events.generated";
import {
  applyEvent,
  createStudyStreamState,
  type StudyStreamState,
} from "@/lib/stream/state";
import { useStudyStream } from "@/lib/stream/useStudyStream";

import type { AdoptionReceipt, SendMessageCommand, StudyRestore, SubmitInteractionCommand } from "./types";
import { StudyContext, type MemoryUndoToast, type StudyContextValue } from "./studyContext";

type StudyProviderProps = {
  initial: StudyRestore;
  // Raised when the study this provider speaks for is gone, so the page can stop presenting it.
  onStudyGone: () => void;
  children: ReactNode;
};

type StreamAction = {
  state: StudyStreamState;
};

// §5.6 compaction toast copy. The DB transcript is untouched; only the model projection shrinks.
const COMPACTION_NOTICE = "Condensed the earlier conversation. The full transcript is untouched.";

function streamReducer(_: StudyStreamState, action: StreamAction): StudyStreamState {
  return action.state;
}

export function StudyProvider({ initial, onStudyGone, children }: StudyProviderProps) {
  const [state, dispatch] = useReducer(streamReducer, initial, createStudyStreamState);
  const [resyncError, setResyncError] = useState<string | null>(null);
  const [pinnedBlockId, setPinnedBlockId] = useState<string | null>(null);
  const [memoryUndo, setMemoryUndo] = useState<MemoryUndoToast | null>(null);
  const [compactionNotice, setCompactionNotice] = useState<string | null>(null);
  const stateRef = useRef(state);
  const resyncingRef = useRef(false);
  const resyncRef = useRef<(reason: StreamResetReason) => void>(() => undefined);
  const queryClient = useQueryClient();

  const onEvent = useCallback(
    (event: StudyStreamEvent): number | null => {
      const application = applyEvent(stateRef.current, event);
      if (application.status === "resync") {
        return null;
      }
      stateRef.current = application.state;
      dispatch({ state: application.state });
      if (application.status === "applied" && updatesLibrary(event)) {
        void queryClient.invalidateQueries({ queryKey: ["library"] });
      }
      if (application.status === "applied" && updatesTopic(event) && application.state.topic !== null) {
        void queryClient.invalidateQueries({ queryKey: ["topic", application.state.topic.id] });
      }
      if (application.status === "applied" && refreshesStudyRestore(event)) {
        resyncRef.current("stream_reset");
      }
      const toast = memoryUndoToast(event);
      if (application.status === "applied" && toast !== null) {
        setMemoryUndo(toast);
      }
      if (application.status === "applied" && event.kind === "study.compacted") {
        setCompactionNotice(COMPACTION_NOTICE);
      }
      return application.state.cursor;
    },
    [queryClient],
  );

  const onReset = useCallback((reason: StreamResetReason) => {
    resyncRef.current(reason);
  }, []);

  const { reconnect } = useStudyStream(initial.id, initial.stream_cursor, { onEvent, onReset });

  const resync = useCallback(
    (reason: StreamResetReason) => {
      if (resyncingRef.current) {
        return;
      }
      resyncingRef.current = true;
      setResyncError(null);
      void getStudyRestore(initial.id)
        .then((restore) => {
          const nextState = createStudyStreamState(restore);
          stateRef.current = nextState;
          dispatch({ state: nextState });
          reconnect(nextState.cursor);
        })
        .catch(() => {
          setResyncError("Reconnecting to the study…");
          window.setTimeout(() => resyncRef.current(reason), 1_000);
        })
        .finally(() => {
          resyncingRef.current = false;
        });
    },
    [initial.id, reconnect],
  );

  resyncRef.current = resync;

  // A 404 here is not a send that failed, it is a study that is no longer there: nothing the learner
  // can do to this message makes it deliverable, and every other control on the page is aimed at the
  // same missing row. The page owes them the way out it already has, not a warning line.
  const sendMessage = useCallback(
    async (command: SendMessageCommand) => {
      try {
        await sendStudyMessage(initial.id, command);
      } catch (error) {
        if (error instanceof HttpError && error.status === 404) {
          onStudyGone();
        }
        throw error;
      }
      setPinnedBlockId(null);
    },
    [initial.id, onStudyGone],
  );

  const submitInteraction = useCallback(
    async (command: SubmitInteractionCommand) => {
      await submitStudyInteraction(initial.id, command);
    },
    [initial.id],
  );

  const acceptPlan = useCallback(
    async (planId: string, version: number): Promise<AdoptionReceipt> => {
      const receipt = await acceptPlanRequest(planId, version);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["library"] }),
        queryClient.invalidateQueries({ queryKey: ["topic", receipt.topic_id] }),
        queryClient.invalidateQueries({ queryKey: ["study", initial.id] }),
      ]);
      return receipt;
    },
    [initial.id, queryClient],
  );

  const undoMemory = useCallback(async () => {
    if (memoryUndo === null) {
      return;
    }
    await undoMemoryEvent(memoryUndo.eventId);
    setMemoryUndo(null);
  }, [memoryUndo]);

  const pinnedBlock = useMemo(
    () => state.blocks.find((block) => block.id === pinnedBlockId) ?? null,
    [pinnedBlockId, state.blocks],
  );

  const dismissCompactionNotice = useCallback(() => setCompactionNotice(null), []);
  const dismissMemoryUndo = useCallback(() => setMemoryUndo(null), []);

  const value = useMemo<StudyContextValue>(
    () => ({
      state,
      resyncError,
      pinnedBlock,
      memoryUndo,
      dismissMemoryUndo,
      compactionNotice,
      dismissCompactionNotice,
      pinBlock: setPinnedBlockId,
      clearPinnedBlock: () => setPinnedBlockId(null),
      sendMessage,
      submitInteraction,
      acceptPlan,
      undoMemory,
    }),
    [
      acceptPlan,
      compactionNotice,
      dismissCompactionNotice,
      dismissMemoryUndo,
      memoryUndo,
      pinnedBlock,
      resyncError,
      sendMessage,
      state,
      submitInteraction,
      undoMemory,
    ],
  );

  return <StudyContext.Provider value={value}>{children}</StudyContext.Provider>;
}

function updatesLibrary(event: StudyStreamEvent): boolean {
  return event.kind === "study.updated" || updatesTopic(event);
}

function updatesTopic(event: StudyStreamEvent): boolean {
  return event.kind === "topic.updated" || event.kind === "plan.updated" || event.kind === "coverage.updated";
}

function refreshesStudyRestore(event: StudyStreamEvent): boolean {
  return event.kind === "topic.updated" || event.kind === "coverage.updated";
}

function memoryUndoToast(event: StudyStreamEvent): MemoryUndoToast | null {
  if (event.kind !== "memory.updated") {
    return null;
  }
  const undoable = event.payload.undoable;
  const eventId = event.payload.undo_event_id;
  const note = event.payload.note;
  if (undoable !== true || typeof eventId !== "number" || !isRecord(note)) {
    return null;
  }
  return {
    eventId,
    observation: typeof note.observation === "string" ? note.observation : "Learner memory updated.",
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
