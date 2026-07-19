import { useCallback, useEffect, useRef, useState } from "react";

import type { StudyStreamEvent } from "./events.generated";
import { StudyEventStream, type StreamResetReason } from "./client";

type StreamHandlers = {
  onEvent: (event: StudyStreamEvent) => number | null;
  onReset: (reason: StreamResetReason) => void;
};

export function useStudyStream(studyId: string, initialCursor: number, handlers: StreamHandlers) {
  const handlersRef = useRef(handlers);
  const cursorRef = useRef(initialCursor);
  const generationRef = useRef(0);
  const [connectionGeneration, setConnectionGeneration] = useState(0);

  handlersRef.current = handlers;

  const reconnect = useCallback((cursor: number) => {
    cursorRef.current = cursor;
    setConnectionGeneration((generation) => generation + 1);
  }, []);

  useEffect(() => {
    const connectionToken = ++generationRef.current;
    const stream = new StudyEventStream(studyId, cursorRef.current, {
      onEvent: (event) => {
        if (connectionToken !== generationRef.current) {
          return null;
        }
        return handlersRef.current.onEvent(event);
      },
      onReset: (reason) => {
        if (connectionToken === generationRef.current) {
          handlersRef.current.onReset(reason);
        }
      },
    });
    stream.connect();
    return () => {
      stream.close();
    };
  }, [connectionGeneration, studyId]);

  return { reconnect };
}
