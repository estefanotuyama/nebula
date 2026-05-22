export const BASE_URL =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000"

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  })
  if (!res.ok) {
    let message = `API error: ${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body?.detail === "string") message = body.detail
    } catch {
      // response body not JSON — keep the default message
    }
    throw new Error(message)
  }
  if (res.status === 204) {
    return undefined as T
  }
  return res.json() as Promise<T>
}

// ─── Types ───

export interface FolderResponse {
  id: string
  name: string
  parent_id: string | null
  study_count: number
  subfolder_count: number
  created_at: string
  updated_at: string
}

export interface StudyListItem {
  id: string
  title: string | null
  summary: string | null
  status: string
  language: string
  source_filename: string | null
  total_slides: number | null
  created_at: string
}

export interface StudyDetail extends StudyListItem {
  source_file_url: string | null
  blocks: unknown[] | null
  generated_at: string | null
  updated_at: string
}

export interface FolderPathItem {
  id: string
  name: string
}

export interface StudyUpdate {
  title?: string
  language?: string
  folder_id?: string
}

export async function updateStudy(id: string, data: StudyUpdate): Promise<StudyDetail> {
  return apiFetch<StudyDetail>(`/studies/${id}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  })
}

export async function deleteStudy(id: string): Promise<void> {
  return apiFetch<void>(`/studies/${id}`, { method: "DELETE" })
}

export interface StudyCreateResponse {
  study_id: string
  status: string
}

export async function retryStudy(id: string): Promise<StudyCreateResponse> {
  return apiFetch<StudyCreateResponse>(`/studies/${id}/retry`, { method: "POST" })
}

export async function listRecentStudies(limit = 1): Promise<StudyListItem[]> {
  return apiFetch<StudyListItem[]>(`/studies/recent?limit=${limit}`)
}

export interface StudyChatMessage {
  role: "user" | "assistant"
  content: string
}

export interface StudyChatBlockContext {
  id?: string
  type: string
}

export interface StudyChatSession {
  id: string
  study_id: string
  title: string
  block_context: StudyChatBlockContext | null
  messages: StudyChatMessage[]
  created_at: string
  updated_at: string
}

export interface StudyChatSessionCreate {
  title?: string
  block_context?: StudyChatBlockContext | null
  messages?: StudyChatMessage[]
}

export interface StudyChatSessionUpdate {
  title?: string
  block_context?: StudyChatBlockContext | null
  messages?: StudyChatMessage[]
}

export async function listStudyChatSessions(
  studyId: string,
): Promise<StudyChatSession[]> {
  return apiFetch<StudyChatSession[]>(`/studies/${studyId}/chat-sessions`)
}

export async function createStudyChatSession(
  studyId: string,
  data: StudyChatSessionCreate,
): Promise<StudyChatSession> {
  return apiFetch<StudyChatSession>(`/studies/${studyId}/chat-sessions`, {
    method: "POST",
    body: JSON.stringify(data),
  })
}

export async function updateStudyChatSession(
  studyId: string,
  sessionId: string,
  data: StudyChatSessionUpdate,
): Promise<StudyChatSession> {
  return apiFetch<StudyChatSession>(
    `/studies/${studyId}/chat-sessions/${sessionId}`,
    {
      method: "PATCH",
      body: JSON.stringify(data),
    },
  )
}

export async function deleteStudyChatSession(
  studyId: string,
  sessionId: string,
): Promise<void> {
  return apiFetch<void>(`/studies/${studyId}/chat-sessions/${sessionId}`, {
    method: "DELETE",
  })
}
