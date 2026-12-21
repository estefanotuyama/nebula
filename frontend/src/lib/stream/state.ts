import type {
  CanvasBlock,
  InteractionProjection,
  JsonRecord,
  RunPhase,
  RunToolActivity,
  RunView,
  SourceStatusView,
  StudyMessage,
  StudyRestore,
} from "@/features/study/types";

import type { StudyStreamEvent } from "./events.generated";

export type StudyStreamState = Omit<StudyRestore, "stream_cursor"> & {
  cursor: number;
  compaction_markers: CompactionMarker[];
};

export type CompactionMarker = {
  event_seq: number;
  after_message_seq: number;
};

export type EventApplication =
  | { state: StudyStreamState; status: "applied" | "dropped" }
  | { state: StudyStreamState; status: "resync"; reason: "gap" | "chat_offset" | "invalid_payload" };

export function createStudyStreamState(restore: StudyRestore): StudyStreamState {
  return {
    ...restore,
    blocks: [...restore.blocks].sort((left, right) => left.position - right.position),
    tool_activity: restore.tool_activity.map((activity) => ({
      ...activity,
      steps: [...activity.steps],
    })),
    cursor: restore.stream_cursor,
    compaction_markers: [],
  };
}

export function applyEvent(state: StudyStreamState, event: StudyStreamEvent): EventApplication {
  if ("event_seq" in event) {
    if (event.event_seq <= state.cursor) {
      return { state, status: "dropped" };
    }
    if (event.event_seq > state.cursor + 1) {
      return { state, status: "resync", reason: "gap" };
    }
  }

  try {
    const nextState = applyPayload(state, event);
    return {
      state: "event_seq" in event ? { ...nextState, cursor: event.event_seq } : nextState,
      status: "applied",
    };
  } catch {
    return { state, status: "resync", reason: "invalid_payload" };
  }
}

function applyPayload(state: StudyStreamState, event: StudyStreamEvent): StudyStreamState {
  switch (event.kind) {
    case "chat.delta":
      return applyChatDelta(state, event.payload.run_id, event.payload.offset, event.payload.text);
    case "chat.sync":
      return applyChatSync(
        state,
        event.payload.run_id,
        event.payload.text,
        event.payload.through_offset,
        event.payload.phase,
      );
    case "run.phase":
      return applyRunPhase(state, event.payload.run_id, event.payload.phase);
    case "tool.activity":
      return applyToolActivity(state, event.payload, event.event_seq);
    case "chat.message":
      return applyChatMessage(state, event.payload);
    case "run.started":
      return {
        ...state,
        active_run: runFromPayload(event.payload, state.active_run),
        run_error: null,
      };
    case "run.completed":
      return clearCompletedRun(state, event.payload);
    case "run.failed":
      return applyRunFailed(state, event.payload);
    case "canvas.patch":
      return applyCanvasPatch(state, event.payload);
    case "canvas.job":
      return applyCanvasJob(state, event.payload);
    case "interaction.recorded":
      return applyInteractionRecorded(state, event.payload);
    case "study.updated":
      return applyStudyUpdate(state, event.payload);
    case "source.status":
      return applySourceStatus(state, event.payload);
    case "source.removed":
      return applySourceRemoved(state, event.payload);
    case "stream.reset":
      throw new Error("stream reset requires a fresh restore");
    case "error":
      throw new Error(event.payload.message);
    case "heartbeat":
    case "plan.updated":
    case "coverage.updated":
    case "memory.updated":
    case "topic.updated":
      return state;
    case "study.compacted":
      return {
        ...state,
        compaction_markers: [
          ...state.compaction_markers,
          {
            event_seq: event.event_seq,
            after_message_seq: requiredNumber(event.payload, "through_message_seq"),
          },
        ],
      };
  }
}

function applyChatDelta(
  state: StudyStreamState,
  runId: string,
  offset: number,
  text: string,
): StudyStreamState {
  const partial = state.partial_chat;
  if (partial === null || partial.run_id !== runId) {
    throw new Error("chat delta arrived before its sync barrier");
  }
  if (offset <= partial.through_offset) {
    return state;
  }
  if (offset !== partial.through_offset + 1) {
    throw new Error("chat delta offset is not contiguous");
  }
  return {
    ...state,
    partial_chat: {
      run_id: runId,
      text: `${partial.text}${text}`,
      through_offset: offset,
      phase: "responding",
    },
  };
}

function applyChatSync(
  state: StudyStreamState,
  runId: string,
  text: string,
  throughOffset: number,
  phase: RunPhase,
): StudyStreamState {
  if (state.partial_chat !== null && state.partial_chat.run_id !== runId) {
    return state;
  }
  return {
    ...state,
    partial_chat: {
      run_id: runId,
      text,
      through_offset: throughOffset,
      phase: requiredRunPhase(phase),
    },
  };
}

function applyRunPhase(
  state: StudyStreamState,
  runId: string,
  phase: RunPhase,
): StudyStreamState {
  if (state.active_run?.id !== runId) {
    throw new Error("run phase does not match the active run");
  }
  if (state.partial_chat !== null && state.partial_chat.run_id !== runId) {
    throw new Error("run phase does not match the partial chat");
  }
  return {
    ...state,
    partial_chat: {
      run_id: runId,
      text: state.partial_chat?.text ?? "",
      through_offset: state.partial_chat?.through_offset ?? 0,
      phase: requiredRunPhase(phase),
    },
  };
}

function applyToolActivity(
  state: StudyStreamState,
  payload: JsonRecord,
  eventSeq: number,
): StudyStreamState {
  const runId = requiredString(payload, "run_id");
  if (state.active_run?.id !== runId) {
    throw new Error("tool activity does not match the active run");
  }
  const step = {
    event_seq: eventSeq,
    tool_name: requiredString(payload, "tool_name"),
  };
  const existing = state.tool_activity.find((activity) => activity.run_id === runId);
  const activity: RunToolActivity = existing
    ? { ...existing, steps: [...existing.steps, step] }
    : { run_id: runId, steps: [step] };
  return {
    ...state,
    tool_activity: existing
      ? state.tool_activity.map((current) => (current.run_id === runId ? activity : current))
      : [...state.tool_activity, activity],
  };
}

function applyChatMessage(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const message = messageFromPayload(payload);
  const messages = state.messages.some((current) => current.id === message.id)
    ? state.messages
    : [...state.messages, message].sort((left, right) => left.seq - right.seq);
  return {
    ...state,
    messages,
    partial_chat: state.partial_chat?.run_id === message.run_id ? null : state.partial_chat,
  };
}

function clearCompletedRun(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const runId = requiredString(payload, "run_id");
  return {
    ...state,
    active_run: state.active_run?.id === runId ? null : state.active_run,
    partial_chat: state.partial_chat?.run_id === runId ? null : state.partial_chat,
  };
}

function applyRunFailed(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  // The learner did not ask for a background report, so its failure is not theirs to see.
  if (payload.trigger === "work_settled") {
    return clearCompletedRun(state, payload);
  }
  const error = isRecord(payload.error) ? payload.error : null;
  return {
    ...clearCompletedRun(state, payload),
    run_error: {
      run_id: requiredString(payload, "run_id"),
      code: (error && optionalString(error, "code")) || "run_execution_failed",
      message: (error && optionalString(error, "message")) || "The run could not be completed.",
    },
  };
}

function applyCanvasPatch(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const canvasVersion = requiredNumber(payload, "canvas_version");
  const operations = requiredArray(payload, "operations");
  let blocks = state.blocks;

  for (const value of operations) {
    const operation = requiredRecord(value, "patch operation");
    const operationKind = requiredString(operation, "op");
    if (operationKind === "append") {
      blocks = [...blocks, ...blocksFromPayload(requiredArray(operation, "blocks"))];
      continue;
    }
    if (operationKind === "insert_after") {
      const anchorId = requiredString(operation, "block_id");
      const anchorIndex = blocks.findIndex((block) => block.id === anchorId);
      if (anchorIndex < 0) {
        throw new Error("insert anchor is missing");
      }
      blocks = [
        ...blocks.slice(0, anchorIndex + 1),
        ...blocksFromPayload(requiredArray(operation, "blocks")),
        ...blocks.slice(anchorIndex + 1),
      ];
      continue;
    }
    if (operationKind === "replace") {
      const replacement = blockFromPayload(requiredRecord(operation.block, "block"));
      const replacementIndex = blocks.findIndex((block) => block.id === replacement.id);
      if (replacementIndex < 0) {
        throw new Error("replacement target is missing");
      }
      blocks = blocks.map((block, index) => (index === replacementIndex ? replacement : block));
      continue;
    }
    throw new Error("unknown patch operation");
  }

  return {
    ...state,
    canvas_version: canvasVersion,
    blocks: blocks.map((block, position) => ({ ...block, position })),
    interactions: interactionsAtCurrentRevisions(
      state.interactions,
      blocks,
    ),
  };
}

function applyInteractionRecorded(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const projection = interactionFromPayload(payload);
  const interactions = [
    ...state.interactions.filter(
      (interaction) =>
        interaction.event_id !== projection.event_id &&
        (interaction.block_id !== projection.block_id ||
          interaction.block_revision !== projection.block_revision),
    ),
    projection,
  ];
  return {
    ...state,
    interactions: interactionsAtCurrentRevisions(interactions, state.blocks),
  };
}

function applyCanvasJob(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const blockId = requiredString(payload, "block_id");
  const status = requiredCanvasStatus(payload, "status");
  return {
    ...state,
    blocks: state.blocks.map((block) =>
      block.id === blockId
        ? {
            ...block,
            status,
            degraded_from: optionalString(payload, "degraded_from") ?? block.degraded_from,
          }
        : block,
    ),
  };
}

function applyStudyUpdate(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const title = optionalString(payload, "title");
  return title === undefined ? state : { ...state, title };
}

function applySourceStatus(state: StudyStreamState, payload: JsonRecord): StudyStreamState {
  const source: SourceStatusView = {
    id: requiredString(payload, "source_id"),
    filename: requiredString(payload, "filename"),
    status: requiredSourceStatus(payload, "status"),
    error_code: optionalString(payload, "error_code") ?? null,
    page_count: optionalNumber(payload, "page_count") ?? null,
    scope: requiredSourceScope(payload, "scope"),
  };
  const known = state.sources.some((current) => current.id === source.id);
  const sources = known
    ? state.sources.map((current) => (current.id === source.id ? source : current))
    : [...state.sources, source];
  return { ...state, sources };
}

function applySourceRemoved(
  state: StudyStreamState,
  payload: JsonRecord,
): StudyStreamState {
  const sourceId = requiredString(payload, "source_id");
  requiredSourceScope(payload, "scope");
  return {
    ...state,
    sources: state.sources.filter((source) => source.id !== sourceId),
    messages: state.messages.map((message) => ({
      ...message,
      attachments: message.attachments?.map((attachment) =>
        attachment.id === sourceId
          ? { ...attachment, removed: true }
          : attachment,
      ),
    })),
  };
}

function requiredSourceScope(payload: JsonRecord, key: string): SourceStatusView["scope"] {
  const value = requiredString(payload, key);
  if (value === "study" || value === "topic") {
    return value;
  }
  throw new Error("invalid source scope");
}

function requiredSourceStatus(payload: JsonRecord, key: string): SourceStatusView["status"] {
  const value = requiredString(payload, key);
  if (value === "uploaded" || value === "parsing" || value === "ready" || value === "failed") {
    return value;
  }
  throw new Error("invalid source status");
}

function requiredRunPhase(value: unknown): RunPhase {
  if (value === "awaiting" || value === "thinking" || value === "tool" || value === "responding") {
    return value;
  }
  throw new Error("invalid run phase");
}

function interactionFromPayload(payload: JsonRecord): InteractionProjection {
  const kind = requiredString(payload, "kind");
  if (kind !== "quiz_answer" && kind !== "predict_reveal_flip") {
    throw new Error("invalid interaction kind");
  }
  const state = requiredRecord(payload.state, "interaction state");
  if (kind === "quiz_answer") {
    if (typeof state.answer !== "string" || typeof state.correct !== "boolean") {
      throw new Error("invalid quiz interaction state");
    }
  }
  if (kind === "predict_reveal_flip" && state.revealed !== true) {
    throw new Error("invalid prediction interaction state");
  }
  return {
    event_id: requiredString(payload, "event_id"),
    block_id: requiredString(payload, "block_id"),
    block_revision: requiredNumber(payload, "block_revision"),
    kind,
    state,
  };
}

function interactionsAtCurrentRevisions(
  interactions: InteractionProjection[],
  blocks: CanvasBlock[],
): InteractionProjection[] {
  const revisions = new Map(blocks.map((block) => [block.id, block.revision]));
  return interactions.filter(
    (interaction) => revisions.get(interaction.block_id) === interaction.block_revision,
  );
}

function runFromPayload(payload: JsonRecord, current: RunView | null): RunView {
  const status = requiredString(payload, "status");
  if (status !== "running" && status !== "cancel_requested" && status !== "queued") {
    throw new Error("invalid run status");
  }
  const trigger = requiredString(payload, "trigger");
  if (
    trigger !== "message" &&
    trigger !== "interaction" &&
    trigger !== "lesson_start" &&
    trigger !== "work_settled"
  ) {
    throw new Error("invalid run trigger");
  }
  return {
    id: requiredString(payload, "run_id"),
    run_seq: optionalNumber(payload, "run_seq") ?? current?.run_seq ?? 0,
    trigger,
    status,
    started_at: optionalString(payload, "started_at") ?? null,
  };
}

function messageFromPayload(payload: JsonRecord): StudyMessage {
  const role = requiredString(payload, "role");
  if (role !== "user" && role !== "assistant") {
    throw new Error("invalid message role");
  }
  const runId = payload.run_id;
  const pinnedBlockId = payload.pinned_block_id;
  if (runId !== null && typeof runId !== "string") {
    throw new Error("invalid message run id");
  }
  if (pinnedBlockId !== null && typeof pinnedBlockId !== "string") {
    throw new Error("invalid pinned block id");
  }
  const attachments = payload.attachments ?? [];
  if (!Array.isArray(attachments)) {
    throw new Error("invalid message attachments");
  }
  return {
    id: requiredString(payload, "id"),
    seq: requiredNumber(payload, "seq"),
    run_id: runId,
    role,
    content: requiredString(payload, "content"),
    pinned_block_id: pinnedBlockId,
    attachments: attachments.map((value: unknown) => {
      const attachment = requiredRecord(value, "message attachment");
      if (typeof attachment.removed !== "boolean") {
        throw new Error("invalid message attachment state");
      }
      return {
        id: requiredString(attachment, "id"),
        filename: requiredString(attachment, "filename"),
        removed: attachment.removed,
      };
    }),
    created_at: requiredString(payload, "created_at"),
  };
}

function blocksFromPayload(values: unknown[]): CanvasBlock[] {
  return values.map((value) => blockFromPayload(requiredRecord(value, "block")));
}

function blockFromPayload(payload: JsonRecord): CanvasBlock {
  const sourceRefs = payload.source_refs;
  if (!Array.isArray(sourceRefs) || !sourceRefs.every(isRecord)) {
    throw new Error("invalid source references");
  }
  return {
    id: requiredString(payload, "id"),
    position: requiredNumber(payload, "position"),
    type: requiredString(payload, "type"),
    revision: requiredNumber(payload, "revision"),
    status: requiredCanvasStatus(payload, "status"),
    semantic_label: requiredString(payload, "semantic_label"),
    payload: requiredRecord(payload.payload, "block payload"),
    source_refs: sourceRefs,
    degraded_from: optionalString(payload, "degraded_from") ?? null,
  };
}

function requiredCanvasStatus(payload: JsonRecord, key: string): CanvasBlock["status"] {
  const value = requiredString(payload, key);
  if (value === "active" || value === "pending" || value === "degraded" || value === "failed") {
    return value;
  }
  throw new Error("invalid canvas block status");
}

function requiredRecord(value: unknown, label: string): JsonRecord {
  if (!isRecord(value)) {
    throw new Error(`${label} must be an object`);
  }
  return value;
}

function requiredArray(payload: JsonRecord, key: string): unknown[] {
  const value = payload[key];
  if (!Array.isArray(value)) {
    throw new Error(`${key} must be an array`);
  }
  return value;
}

function requiredString(payload: JsonRecord, key: string): string {
  const value = payload[key];
  if (typeof value !== "string") {
    throw new Error(`${key} must be a string`);
  }
  return value;
}

function optionalString(payload: JsonRecord, key: string): string | undefined {
  const value = payload[key];
  if (value === undefined || value === null) {
    return undefined;
  }
  if (typeof value !== "string") {
    throw new Error(`${key} must be a string`);
  }
  return value;
}

function requiredNumber(payload: JsonRecord, key: string): number {
  const value = payload[key];
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`${key} must be a number`);
  }
  return value;
}

function optionalNumber(payload: JsonRecord, key: string): number | undefined {
  const value = payload[key];
  if (value === undefined || value === null) {
    return undefined;
  }
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`${key} must be a number`);
  }
  return value;
}

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
