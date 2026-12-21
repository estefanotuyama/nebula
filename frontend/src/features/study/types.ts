export type JsonRecord = Record<string, unknown>;

export type StudyMessage = {
  id: string;
  seq: number;
  run_id: string | null;
  role: "user" | "assistant";
  content: string;
  pinned_block_id: string | null;
  attachments?: MessageAttachment[];
  created_at: string;
};

export type MessageAttachment = {
  id: string;
  filename: string;
  removed: boolean;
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
  kind: "quiz_answer" | "predict_reveal_flip";
  state: JsonRecord;
};

export type QuizAnswerInteraction = {
  event_id: string;
  block_id: string;
  block_revision: number;
  kind: "quiz_answer";
  payload: { answer: string };
};

export type PredictRevealFlipInteraction = {
  event_id: string;
  block_id: string;
  block_revision: number;
  kind: "predict_reveal_flip";
  payload: Record<string, never>;
};

export type SubmitInteractionCommand =
  | QuizAnswerInteraction
  | PredictRevealFlipInteraction;

export type InteractionReceipt = {
  study_id: string;
  event_id: string;
  block_id: string;
  block_revision: number;
  kind: InteractionProjection["kind"];
  delivery: "queued" | "immediate";
  state: JsonRecord;
  run_id: string | null;
};

export type SendMessageCommand = {
  content: string;
  pinned_block_id: string | null;
  source_ids: string[];
  client_message_id: string;
};

export type RunView = {
  id: string;
  run_seq: number;
  trigger: "message" | "interaction" | "lesson_start" | "work_settled";
  status: "queued" | "running" | "cancel_requested";
  started_at: string | null;
};

export type CancelRunReceipt = {
  run_id: string;
  status: RunView["status"] | "completed" | "failed" | "cancelled";
};

export type PartialChatView = {
  run_id: string;
  text: string;
  through_offset: number;
  phase: RunPhase;
};

export type RunError = {
  run_id: string;
  code: string;
  message: string;
};

export type RunPhase = "awaiting" | "thinking" | "tool" | "responding";

export type ToolActivityStep = {
  event_seq: number;
  tool_name: string;
};

export type RunToolActivity = {
  run_id: string;
  steps: ToolActivityStep[];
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
  current_plan_item_id: string | null;
  current_item_title: string | null;
  current_item_covered: boolean;
  covered_item_count: number;
  plan_item_count: number;
};

export type SourceScope = "study" | "topic";

export type SourceStatusView = {
  id: string;
  filename: string;
  status: "uploaded" | "parsing" | "ready" | "failed";
  error_code: string | null;
  page_count: number | null;
  scope: SourceScope;
};

export type SourceUploadReceipt = {
  source_id: string;
  study_id: string;
  filename: string;
  status: "uploaded" | "parsing" | "ready" | "failed";
  scope: SourceScope;
};

export type SourceDeleteReceipt = {
  id: string;
  deleted: true;
  scope: SourceScope;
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
  run_error: RunError | null;
  partial_chat: PartialChatView | null;
  tool_activity: RunToolActivity[];
  pending_jobs: PendingJobView[];
  action_chips: ActionChipView[];
  topic: TopicStripView | null;
  sources: SourceStatusView[];
  stream_cursor: number;
};

export type SoftDeleteReceipt = {
  id: string;
  deleted: boolean;
};

export type StudyTitleReceipt = {
  id: string;
  title: string;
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

export type PlanItemState = "not_started" | "in_progress" | "covered";

export type TopicPlanItem = {
  id: string;
  item_key: string;
  title: string;
  objective: string;
  prerequisites: string[];
  page_ranges: { source_id: string; start_page: number; end_page: number }[];
  state: PlanItemState;
  study_id: string | null;
  has_canvas: boolean;
};

export type TopicPlan = {
  id: string;
  version: number;
  title: string;
  overview: string;
  items: TopicPlanItem[];
};

export type TopicStudy = {
  id: string;
  title: string;
  language: string;
  plan_item_id: string | null;
  last_activity_at: string;
};

export type TopicDashboard = {
  id: string;
  name: string;
  goal: string;
  accepted_plan: TopicPlan | null;
  next_plan_item_id: string | null;
  studies: TopicStudy[];
};

export type AdoptionReceipt = {
  kind: "adoption_receipt";
  plan_id: string;
  version: number;
  topic_id: string;
  study_id: string;
  plan_item_id: string | null;
  event_seq: number;
};

export type LessonLaunch = {
  kind: "lesson_launch";
  topic_id: string;
  study_id: string;
  plan_item_id: string | null;
  run_id: string;
  route: string;
};

export type TopicStudyReceipt = {
  kind: "topic_study_receipt";
  topic_id: string;
  study_id: string;
  route: string;
};

export type MemoryUndoReceipt = {
  event_id: number;
  event_seq: number;
  restored_note: {
    id: string;
    scope: "user" | "topic";
    concept_key: string;
    kind: string;
    observation: string;
    basis: "stated" | "inferred";
    status: "active" | "resolved" | "superseded";
    last_observed_at: string;
  } | null;
  already_undone: boolean;
};
