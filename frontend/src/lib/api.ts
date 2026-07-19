import type {
  AdoptionReceipt,
  InteractionReceipt,
  LessonLaunch,
  LibraryResponse,
  MemoryUndoReceipt,
  SendMessageCommand,
  StudyRestore,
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
    throw new Error(`Request failed with ${response.status}`);
  }
  return (await response.json()) as T;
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

export function createStudy(message: string): Promise<StudyRestore> {
  const formData = new FormData();
  formData.append("message", message);
  return requestJson<StudyRestore>("/studies", {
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

export function undoMemoryEvent(eventId: number): Promise<MemoryUndoReceipt> {
  return requestJson<MemoryUndoReceipt>(`/memory/events/${eventId}/undo`, {
    method: "POST",
  });
}
