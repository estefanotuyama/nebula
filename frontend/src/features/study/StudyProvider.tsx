import { useCallback, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  getStudyRestore,
  sendStudyMessage,
  submitStudyInteraction,
} from "@/lib/api";
import { type StreamResetReason } from "@/lib/stream/client";
import { type StudyStreamEvent } from "@/lib/stream/events.generated";
import {
  applyEvent,
  createStudyStreamState,
  type StudyStreamState,
} from "@/lib/stream/state";
import { useStudyStream } from "@/lib/stream/useStudyStream";

import type { StudyRestore } from "./types";
import type { SendMessageCommand, SubmitInteractionCommand } from "./types";
import { StudyContext, type StudyContextValue } from "./studyContext";

type StudyProviderProps = {
  initial: StudyRestore;
  children: ReactNode;
};

type StreamAction = {
  state: StudyStreamState;
};

function streamReducer(_: StudyStreamState, action: StreamAction): StudyStreamState {
  return action.state;
}

export function StudyProvider({ initial, children }: StudyProviderProps) {
  const [state, dispatch] = useReducer(streamReducer, initial, createStudyStreamState);
  const [resyncError, setResyncError] = useState<string | null>(null);
  const [pinnedBlockId, setPinnedBlockId] = useState<string | null>(null);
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

  const sendMessage = useCallback(
    async (command: SendMessageCommand) => {
      await sendStudyMessage(initial.id, command);
      setPinnedBlockId(null);
    },
    [initial.id],
  );

  const submitInteraction = useCallback(
    async (command: SubmitInteractionCommand) => {
      await submitStudyInteraction(initial.id, command);
    },
    [initial.id],
  );

  const pinnedBlock = useMemo(
    () => state.blocks.find((block) => block.id === pinnedBlockId) ?? null,
    [pinnedBlockId, state.blocks],
  );

  const value = useMemo<StudyContextValue>(
    () => ({
      state,
      resyncError,
      pinnedBlock,
      pinBlock: setPinnedBlockId,
      clearPinnedBlock: () => setPinnedBlockId(null),
      sendMessage,
      submitInteraction,
    }),
    [pinnedBlock, resyncError, sendMessage, state, submitInteraction],
  );

  return <StudyContext.Provider value={value}>{children}</StudyContext.Provider>;
}

function updatesLibrary(event: StudyStreamEvent): boolean {
  return event.kind === "study.updated" || event.kind === "topic.updated" || event.kind === "coverage.updated";
}
