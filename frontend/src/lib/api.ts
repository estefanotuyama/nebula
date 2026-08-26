import type {
  AdoptionReceipt,
  CancelRunReceipt,
  InteractionReceipt,
  LessonLaunch,
  LibraryResponse,
  MemoryUndoReceipt,
  SendMessageCommand,
  SoftDeleteReceipt,
  SourceUploadReceipt,
  StudyRestore,
  StudyTitleReceipt,
  SubmitInteractionCommand,
  TopicDashboard,
  TopicStudyReceipt,
} from "@/features/study/types";

async function requestJson<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, {
    ...init,
    headers: {
      Accept: "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    throw new HttpError(await problemMessage(response), response.status);
  }
  return (await response.json()) as T;
}

// Carries the status so callers can tell "this will never work" from "try again". Without it every
// failure looks retryable, and a deleted study sits on a loading screen through three retries before
// it can offer a way out -- indefinitely if the tab is backgrounded, since retries pause there.
export class HttpError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "HttpError";
  }
}

export function isRetriableFailure(error: unknown): boolean {
  return !(error instanceof HttpError) || error.status >= 500;
}

async function problemMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "message" in body) {
      const message = (body as { message: unknown }).message;
      if (typeof message === "string") {
        return message;
      }
    }
  } catch {
    // fall through to the status-only message
  }
  return `Request failed with ${response.status}`;
}

export function getLibrary(): Promise<LibraryResponse> {
  return requestJson<LibraryResponse>("/library");
}

export function getStudyRestore(studyId: string): Promise<StudyRestore> {
  return requestJson<StudyRestore>(`/studies/${studyId}`);
}

export function getTopic(topicId: string): Promise<TopicDashboard> {
  return requestJson<TopicDashboard>(`/topics/${topicId}`);
}

export function acceptPlan(planId: string, version: number): Promise<AdoptionReceipt> {
  return requestJson<AdoptionReceipt>(`/plans/${planId}/accept`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ version }),
  });
}

export function startTopicLesson(
  topicId: string,
  planItemId: string | null,
  clientRequestId: string,
): Promise<LessonLaunch> {
  return requestJson<LessonLaunch>(`/topics/${topicId}/lessons`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plan_item_id: planItemId, client_request_id: clientRequestId }),
  });
}

export function createTopicStudy(topicId: string, clientRequestId: string): Promise<TopicStudyReceipt> {
  return requestJson<TopicStudyReceipt>(`/topics/${topicId}/studies`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_request_id: clientRequestId }),
  });
}

export function createStudy(message: string, file?: File | null): Promise<StudyRestore> {
  const formData = new FormData();
  if (message.trim() !== "") {
    formData.append("message", message);
  }
  if (file) {
    formData.append("file", file);
  }
  return requestJson<StudyRestore>("/studies", {
    method: "POST",
    body: formData,
  });
}

export function attachStudySource(studyId: string, file: File): Promise<SourceUploadReceipt> {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson<SourceUploadReceipt>(`/studies/${studyId}/sources`, {
    method: "POST",
    body: formData,
  });
}

export function sendStudyMessage(
  studyId: string,
  command: SendMessageCommand,
): Promise<void> {
  return requestJson<void>(`/studies/${studyId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(command),
  });
}

export function submitStudyInteraction(
  studyId: string,
  command: SubmitInteractionCommand,
): Promise<InteractionReceipt> {
  return requestJson<InteractionReceipt>(`/studies/${studyId}/interactions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(command),
  });
}

export function cancelRun(runId: string): Promise<CancelRunReceipt> {
  return requestJson<CancelRunReceipt>(`/runs/${runId}/cancel`, { method: "POST" });
}

export function undoMemoryEvent(eventId: number): Promise<MemoryUndoReceipt> {
  return requestJson<MemoryUndoReceipt>(`/memory/events/${eventId}/undo`, {
    method: "POST",
  });
}

export function renameStudy(studyId: string, title: string): Promise<StudyTitleReceipt> {
  return requestJson<StudyTitleReceipt>(`/studies/${studyId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

export function deleteStudy(studyId: string): Promise<SoftDeleteReceipt> {
  return requestJson<SoftDeleteReceipt>(`/studies/${studyId}`, { method: "DELETE" });
}

export function restoreStudy(studyId: string): Promise<SoftDeleteReceipt> {
  return requestJson<SoftDeleteReceipt>(`/studies/${studyId}/restore`, { method: "POST" });
}

export function deleteTopic(topicId: string): Promise<SoftDeleteReceipt> {
  return requestJson<SoftDeleteReceipt>(`/topics/${topicId}`, { method: "DELETE" });
}

export function restoreTopic(topicId: string): Promise<SoftDeleteReceipt> {
  return requestJson<SoftDeleteReceipt>(`/topics/${topicId}/restore`, { method: "POST" });
}
