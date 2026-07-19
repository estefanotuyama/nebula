export type JsonRecord = Record<string, unknown>;

export type StudyMessage = {
  id: string;
  seq: number;
  run_id: string | null;
  role: "user" | "assistant";
  content: string;
  pinned_block_id: string | null;
  created_at: string;
};

export type CanvasBlockStatus = "active" | "pending" | "degraded" | "failed";

export type CanvasBlock = {
  id: string;
  position: number;
  type: string;
  revision: number;
  status: CanvasBlockStatus;
  semantic_label: string;
  payload: JsonRecord;
  source_refs: JsonRecord[];
  degraded_from: string | null;
};

export type InteractionProjection = {
  event_id: string;
  block_id: string;
  block_revision: number;
  kind: string;
  state: JsonRecord;
};

export type RunView = {
  id: string;
  run_seq: number;
  trigger: "message" | "interaction" | "lesson_start" | "source_ready";
  status: "queued" | "running" | "cancel_requested";
  started_at: string | null;
};

export type PartialChatView = {
  run_id: string;
  text: string;
  through_offset: number;
};

export type PendingJobView = {
  id: string;
  block_id: string;
  expected_block_revision: number;
  status: "queued" | "running";
};

export type ActionChipView = {
  kind: string;
  label: string;
  target_id: string;
};

export type TopicStripView = {
  id: string;
  name: string;
  goal: string;
};

export type SourceStatusView = {
  id: string;
  filename: string;
  status: "uploaded" | "parsing" | "ready" | "failed";
  error_code: string | null;
  page_count: number | null;
};

export type StudyRestore = {
  id: string;
  title: string;
  language: string;
  canvas_version: number;
  messages: StudyMessage[];
  blocks: CanvasBlock[];
  interactions: InteractionProjection[];
  active_run: RunView | null;
  queued_runs: RunView[];
  partial_chat: PartialChatView | null;
  pending_jobs: PendingJobView[];
  action_chips: ActionChipView[];
  topic: TopicStripView | null;
  sources: SourceStatusView[];
  stream_cursor: number;
};

export type LibraryTopic = {
  id: string;
  name: string;
  goal: string;
};

export type LibraryStudy = {
  id: string;
  title: string;
  language: string;
  last_activity_at: string;
};

export type LibraryResponse = {
  topics: LibraryTopic[];
  studies: LibraryStudy[];
};
