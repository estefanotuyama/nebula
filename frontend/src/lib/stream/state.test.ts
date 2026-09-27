import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, test } from "vitest";

import type { StudyRestore } from "@/features/study/types";

import type { StudyStreamEvent } from "./events.generated";
import { applyEvent, createStudyStreamState } from "./state";

type GoldenFixture = {
  initial_cursor: number;
  events: StudyStreamEvent[];
};

// Reducer tests read the backend's canonical fixtures directly, so the two seam suites cannot drift by copy.
function fixture(name: string): GoldenFixture {
  return JSON.parse(
    readFileSync(
      resolve(process.cwd(), `../backend/tests/seam/fixtures/${name}`),
      "utf8",
    ),
  ) as GoldenFixture;
}

function restore(cursor: number): StudyRestore {
  return {
    id: "study-1",
    title: "Commit ordering",
    language: "en",
    canvas_version: 0,
    messages: [],
    blocks: [],
    interactions: [],
    active_run: null,
    queued_runs: [],
    run_error: null,
    partial_chat: null,
    tool_activity: [],
    pending_jobs: [],
    action_chips: [],
    topic: null,
    sources: [],
    stream_cursor: cursor,
  };
}

test("replays the golden durable event sequence", () => {
  const golden = fixture("replay.json");
  let state = createStudyStreamState(restore(golden.initial_cursor));

  for (const event of golden.events) {
    const application = applyEvent(state, event);
    expect(application.status).toBe("applied");
    state = application.state;
  }

  expect(state.cursor).toBe(6);
  expect(state.messages).toHaveLength(1);
  expect(state.messages[0]?.content).toBe("First answer");
  expect(state.active_run).toBeNull();
  expect(state.tool_activity[0]).toEqual({
    run_id: "11111111-1111-4111-8111-111111111111",
    steps: [{ event_seq: 2, tool_name: "compose_canvas" }],
  });
});

test("groups durable tool activity by run", () => {
  let state = createStudyStreamState(restore(0));
  state = applyEvent(state, {
    protocol_version: 2,
    event_seq: 1,
    kind: "run.started",
    payload: { run_id: "run-1", trigger: "message", status: "running" },
  } as StudyStreamEvent).state;

  const application = applyEvent(state, {
    protocol_version: 2,
    event_seq: 2,
    kind: "tool.activity",
    payload: { run_id: "run-1", tool_name: "compose_canvas" },
  } as StudyStreamEvent);

  expect(application.status).toBe("applied");
  expect(application.state.tool_activity).toEqual([
    {
      run_id: "run-1",
      steps: [{ event_seq: 2, tool_name: "compose_canvas" }],
    },
  ]);
});

test("tracks private thinking separately from awaiting and visible text", () => {
  const initial = restore(0);
  initial.active_run = {
    id: "run-1",
    run_seq: 1,
    trigger: "message",
    status: "running",
    started_at: null,
  };
  let state = createStudyStreamState(initial);

  state = applyEvent(state, {
    protocol_version: 2,
    kind: "run.phase",
    payload: { run_id: "run-1", phase: "thinking" },
  }).state;
  expect(state.partial_chat?.phase).toBe("thinking");
  expect(state.partial_chat?.text).toBe("");

  state = applyEvent(state, {
    protocol_version: 2,
    kind: "chat.delta",
    payload: { run_id: "run-1", offset: 1, text: "Visible" },
  }).state;
  expect(state.partial_chat?.phase).toBe("responding");
  expect(state.partial_chat?.text).toBe("Visible");
});

test("surfaces a failed run and clears the error when the next run starts", () => {
  const initial = restore(1);
  initial.active_run = {
    id: "run-1",
    run_seq: 1,
    trigger: "message",
    status: "running",
    started_at: null,
  };
  let state = createStudyStreamState(initial);

  const failed = applyEvent(state, {
    protocol_version: 2,
    event_seq: 2,
    kind: "run.failed",
    payload: {
      run_id: "run-1",
      run_seq: 1,
      trigger: "message",
      status: "failed",
      error: {
        code: "run_execution_failed",
        message: "The run could not be completed.",
        retryable: true,
      },
    },
  } as StudyStreamEvent);

  expect(failed.status).toBe("applied");
  state = failed.state;
  expect(state.active_run).toBeNull();
  expect(state.run_error).toEqual({
    run_id: "run-1",
    code: "run_execution_failed",
    message: "The run could not be completed.",
  });

  const restarted = applyEvent(state, {
    protocol_version: 2,
    event_seq: 3,
    kind: "run.started",
    payload: {
      run_id: "run-2",
      run_seq: 2,
      trigger: "message",
      status: "running",
    },
  } as StudyStreamEvent);

  expect(restarted.status).toBe("applied");
  expect(restarted.state.run_error).toBeNull();
  expect(restarted.state.active_run?.id).toBe("run-2");
});

test("restored failure matches the live failed event at the same cursor", () => {
  const initial = restore(1);
  initial.active_run = {
    id: "run-1",
    run_seq: 1,
    trigger: "message",
    status: "running",
    started_at: null,
  };
  const failed = applyEvent(createStudyStreamState(initial), {
    protocol_version: 2,
    event_seq: 2,
    kind: "run.failed",
    payload: {
      run_id: "run-1",
      run_seq: 1,
      trigger: "message",
      status: "failed",
      error: {
        code: "interrupted",
        message: "The run was interrupted by a process restart.",
        retryable: true,
      },
    },
  } as StudyStreamEvent).state;
  const snapshot = restore(2);
  snapshot.run_error = failed.run_error;

  const restored = createStudyStreamState(snapshot);
  expect(restored.run_error).toEqual(failed.run_error);
  expect(restored.active_run).toEqual(failed.active_run);
  expect(restored.cursor).toBe(failed.cursor);
});

test("drops the golden duplicate event before applying the next event", () => {
  const golden = fixture("duplicate.json");
  let state = createStudyStreamState(restore(golden.initial_cursor));

  const duplicate = applyEvent(state, golden.events[0]!);
  state = duplicate.state;
  const next = applyEvent(state, golden.events[1]!);

  expect(duplicate.status).toBe("dropped");
  expect(next.status).toBe("applied");
  expect(next.state.cursor).toBe(5);
});

test("requests snapshot resync for the golden sequence gap", () => {
  const golden = fixture("gap.json");
  const state = createStudyStreamState(restore(golden.initial_cursor));
  const application = applyEvent(state, golden.events[0]!);

  expect(application.status).toBe("resync");
  expect(application.state).toBe(state);
  expect(application.state.cursor).toBe(1);
});

test("requests snapshot resync for the golden stream reset", () => {
  const golden = fixture("stream_reset.json");
  const state = createStudyStreamState(restore(golden.initial_cursor));
  const application = applyEvent(state, golden.events[0]!);

  expect(application.status).toBe("resync");
  expect(application.state).toBe(state);
});

test("requests snapshot resync when a durable payload fails to reduce", () => {
  const state = createStudyStreamState(restore(1));

  const application = applyEvent(state, {
    protocol_version: 2,
    event_seq: 2,
    kind: "canvas.patch",
    payload: {
      canvas_version: 1,
      operations: [
        { op: "insert_after", block_id: "missing-anchor", blocks: [] },
      ],
    },
  } as StudyStreamEvent);

  expect(application.status).toBe("resync");
  if (application.status === "resync") {
    expect(application.reason).toBe("invalid_payload");
  }
  expect(application.state).toBe(state);
  expect(application.state.cursor).toBe(1);
});

test("replaces only the synced run's partial chat and appends contiguous deltas", () => {
  const golden = fixture("sync_barrier.json");
  let state = createStudyStreamState(restore(golden.initial_cursor));

  for (const event of golden.events) {
    const application = applyEvent(state, event);
    expect(application.status).toBe("applied");
    state = application.state;
  }

  expect(state.cursor).toBe(5);
  expect(state.partial_chat).toEqual({
    run_id: "22222222-2222-4222-8222-222222222222",
    text: "Buffered delta",
    through_offset: 3,
    phase: "responding",
  });
});

test("upserts sources as source.status events arrive", () => {
  let state = createStudyStreamState(restore(0));

  const uploaded = applyEvent(state, {
    protocol_version: 2,
    event_seq: 1,
    kind: "source.status",
    payload: {
      source_id: "src-1",
      filename: "deck.pptx",
      status: "parsing",
      error_code: null,
      page_count: null,
      scope: "study",
    },
  } as StudyStreamEvent);
  expect(uploaded.status).toBe("applied");
  state = uploaded.state;
  expect(state.sources).toHaveLength(1);
  expect(state.sources[0]?.status).toBe("parsing");

  const ready = applyEvent(state, {
    protocol_version: 2,
    event_seq: 2,
    kind: "source.status",
    payload: {
      source_id: "src-1",
      filename: "deck.pptx",
      status: "ready",
      error_code: null,
      page_count: 3,
      scope: "topic",
    },
  } as StudyStreamEvent);
  state = ready.state;
  expect(state.sources).toHaveLength(1);
  expect(state.sources[0]).toEqual({
    id: "src-1",
    filename: "deck.pptx",
    status: "ready",
    error_code: null,
    page_count: 3,
    scope: "topic",
  });
});

test("removes a source when its durable removal event arrives", () => {
  const initial = restore(0);
  initial.messages = [
    {
      id: "message-1",
      seq: 1,
      run_id: "run-1",
      role: "user",
      content: "Read this",
      pinned_block_id: null,
      created_at: "2026-09-22T00:00:00Z",
      attachments: [{ id: "src-1", filename: "deck.pptx", removed: false }],
    },
  ];
  initial.sources = [
    {
      id: "src-1",
      filename: "deck.pptx",
      status: "ready",
      error_code: null,
      page_count: 3,
      scope: "study",
    },
  ];
  const state = createStudyStreamState(initial);

  const removed = applyEvent(state, {
    protocol_version: 2,
    event_seq: 1,
    kind: "source.removed",
    payload: { source_id: "src-1", scope: "study" },
  } as StudyStreamEvent);

  expect(removed.status).toBe("applied");
  expect(removed.state.sources).toEqual([]);
  expect(removed.state.messages[0]?.attachments).toEqual([
    { id: "src-1", filename: "deck.pptx", removed: true },
  ]);
});

test("live attributed message agrees with restore shape and a plain message is empty", () => {
  let state = createStudyStreamState(restore(0));
  for (const [eventSeq, attachments] of [
    [1, [{ id: "src-1", filename: "deck.pptx", removed: false }]],
    [2, []],
  ] as const) {
    state = applyEvent(state, {
      protocol_version: 2,
      event_seq: eventSeq,
      kind: "chat.message",
      payload: {
        id: `message-${eventSeq}`,
        seq: eventSeq,
        run_id: `run-${eventSeq}`,
        role: "user",
        content: "Question",
        pinned_block_id: null,
        attachments,
        created_at: "2026-09-22T00:00:00Z",
      },
    } as StudyStreamEvent).state;
  }
  expect(state.messages.map((message) => message.attachments)).toEqual([
    [{ id: "src-1", filename: "deck.pptx", removed: false }],
    [],
  ]);
});

test("applies study.compacted as a live inline marker without changing the transcript", () => {
  const initial = restore(4);
  initial.messages = [
    {
      id: "m-1",
      seq: 1,
      run_id: "r-1",
      role: "user",
      content: "First question",
      pinned_block_id: null,
      created_at: "2026-07-19T00:00:00Z",
    },
    {
      id: "m-2",
      seq: 2,
      run_id: "r-2",
      role: "user",
      content: "Arrived before delayed compaction feedback",
      pinned_block_id: null,
      created_at: "2026-07-19T00:00:01Z",
    },
  ];
  const state = createStudyStreamState(initial);

  const application = applyEvent(state, {
    protocol_version: 2,
    event_seq: 5,
    kind: "study.compacted",
    payload: {
      through_run_seq: 1,
      through_message_seq: 1,
      stats: { compacted_runs: 1 },
    },
  } as StudyStreamEvent);

  expect(application.status).toBe("applied");
  expect(application.state.cursor).toBe(5);
  expect(application.state.messages).toEqual(state.messages);
  expect(application.state.compaction_markers).toEqual([
    { event_seq: 5, after_message_seq: 1 },
  ]);
  expect(createStudyStreamState(initial).compaction_markers).toEqual([]);
});

test("applies memory.updated as a replayable no-op that advances the cursor", () => {
  const state = createStudyStreamState(restore(2));
  const application = applyEvent(state, {
    protocol_version: 2,
    event_seq: 3,
    kind: "memory.updated",
    payload: {
      action: "upsert",
      undo_event_id: 41,
      undoable: true,
      note: { observation: "Prefer concrete examples." },
    },
  } as StudyStreamEvent);

  expect(application.status).toBe("applied");
  expect(application.state.cursor).toBe(3);
});

test("applies the golden interaction projection only at its current block revision", () => {
  const golden = fixture("interaction.json");
  const initial = restore(golden.initial_cursor);
  initial.blocks = [
    {
      id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      position: 0,
      type: "quiz",
      revision: 1,
      status: "active",
      semantic_label: "Mutex quiz",
      payload: { question: "Which lock has one owner?" },
      source_refs: [],
      degraded_from: null,
    },
  ];

  const application = applyEvent(
    createStudyStreamState(initial),
    golden.events[0]!,
  );

  expect(application.status).toBe("applied");
  expect(application.state.interactions).toEqual([
    {
      event_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
      block_id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      block_revision: 1,
      kind: "quiz_answer",
      state: {
        answered: true,
        answer: "Mutex",
        correct: true,
        revealed: true,
        correct_answer: "Mutex",
      },
    },
  ]);
});
