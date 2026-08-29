import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { StudyRestore, TopicDashboard } from "@/features/study/types";

import App from "./App";
import { server } from "./test/server";

const bootstrap: StudyRestore = {
  id: "study-1",
  title: "Teach me commit ordering",
  language: "en",
  canvas_version: 0,
  messages: [
    {
      id: "message-1",
      seq: 1,
      run_id: "run-1",
      role: "user",
      content: "Teach me commit ordering",
      pinned_block_id: null,
      created_at: "2026-07-19T12:00:00+00:00",
    },
  ],
  blocks: [],
  interactions: [],
  active_run: {
    id: "run-1",
    run_seq: 1,
    trigger: "message",
    status: "running",
    started_at: "2026-07-19T12:00:00+00:00",
  },
  queued_runs: [],
  partial_chat: null,
  tool_activity: [],
  pending_jobs: [],
  action_chips: [],
  topic: null,
  sources: [],
  stream_cursor: 2,
};

const topicDashboard: TopicDashboard = {
  id: "topic-1",
  name: "Databases",
  goal: "Understand transactions",
  accepted_plan: {
    id: "plan-1",
    version: 1,
    title: "Transaction foundations",
    overview: "Build foundations before applying them.",
    items: [
      {
        id: "item-1",
        item_key: "foundation",
        title: "Foundation",
        objective: "Explain transaction boundaries.",
        prerequisites: [],
        page_ranges: [],
        state: "in_progress",
        study_id: "study-1",
        has_canvas: true,
      },
      {
        id: "item-2",
        item_key: "application",
        title: "Application",
        objective: "Apply transaction boundaries safely.",
        prerequisites: ["foundation"],
        page_ranges: [],
        state: "not_started",
        study_id: null,
        has_canvas: false,
      },
    ],
  },
  next_plan_item_id: "item-1",
  studies: [
    {
      id: "study-1",
      title: "Planning study",
      language: "en",
      plan_item_id: "item-1",
      last_activity_at: "2026-07-19T12:00:00+00:00",
    },
  ],
};

function streamResponse(): HttpResponse<string> {
  return new HttpResponse(
    'event: heartbeat\ndata: {"protocol_version":2,"kind":"heartbeat","payload":{}}\n\n',
    { headers: { "Content-Type": "text/event-stream" } },
  );
}

test("creates a study from Home and opens the bootstrap shell", async () => {
  let submittedMessage = "";
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [{ id: "topic-1", name: "Databases", goal: "Understand transactions" }],
        studies: [],
      }),
    ),
    http.post("/studies", async ({ request }) => {
      submittedMessage = String((await request.formData()).get("message"));
      return HttpResponse.json(bootstrap, { status: 201 });
    }),
    http.get("/studies/study-1/events", () => streamResponse()),
  );
  window.history.replaceState(null, "", "/");
  render(<App />);

  // One page-title treatment: the app's serif voice at display size is optically corrected wherever
  // it appears. The canvas headings have carried tracking-tight since they shipped and the page
  // titles in the same face at 32-36px were left at letter-spacing: normal.
  expect(screen.getByRole("heading", { name: "What would you like to learn?" })).toHaveClass(
    "serif",
    "tracking-tight",
  );
  expect(await screen.findByText("Databases")).toBeInTheDocument();

  fireEvent.change(screen.getByRole("textbox", { name: "Ask a question or name a topic" }), {
    target: { value: "Teach me commit ordering" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => expect(submittedMessage).toBe("Teach me commit ordering"));
  const study = await screen.findByRole("main", { name: "Study" });
  expect(study).not.toHaveAttribute("data-phase");
  expect(
    within(screen.getByRole("navigation", { name: "Breadcrumb" })).getByText("Teach me commit ordering"),
  ).toBeInTheDocument();
  expect(
    within(screen.getByRole("region", { name: "Tutor conversation" })).getByText("Teach me commit ordering", {
      selector: "article p",
    }),
  ).toBeInTheDocument();
});

test("New study navigation explicitly focuses Home without passive autofocus", async () => {
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [{ id: "topic-1", name: "Databases", goal: "Understand transactions" }],
        studies: [],
      }),
    ),
    http.get("/topics/topic-1", () => HttpResponse.json(topicDashboard)),
  );
  window.history.replaceState(null, "", "/topics/topic-1");
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Databases" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "New study" }));

  const composer = await screen.findByRole("textbox", { name: "Ask a question or name a topic" });
  await waitFor(() => expect(composer).toHaveFocus());
});

test("keeps the split study frame with the canvas scroll pane viewport-bound", async () => {
  const splitBootstrap: StudyRestore = {
    ...bootstrap,
    blocks: [
      {
        id: "block-1",
        position: 0,
        type: "heading",
        revision: 1,
        status: "active",
        semantic_label: "Canvas",
        payload: { level: 1, text: "Canvas" },
        source_refs: [],
        degraded_from: null,
      },
    ],
  };
  server.use(http.get("/studies/study-1/events", () => streamResponse()));
  window.history.replaceState({ bootstrap: splitBootstrap }, "", "/studies/study-1");
  render(<App />);

  const study = await screen.findByRole("main", { name: "Study" });
  const canvas = screen.getByLabelText("Lesson canvas");
  const canvasPane = canvas.parentElement;

  expect(study).not.toHaveAttribute("data-phase");
  expect(study).toHaveClass("h-dvh", "overflow-hidden");
  expect(canvasPane).toHaveClass("min-h-0", "overflow-y-auto");
  expect(screen.getByRole("region", { name: "Tutor conversation" })).toHaveClass("min-h-0");
});

test("pins a canvas block into the message composer", async () => {
  const splitBootstrap: StudyRestore = {
    ...bootstrap,
    blocks: [
      {
        id: "block-1",
        position: 0,
        type: "heading",
        revision: 1,
        status: "active",
        semantic_label: "Canvas",
        payload: { level: 1, text: "Canvas" },
        source_refs: [],
        degraded_from: null,
      },
    ],
  };
  let sent: Record<string, unknown> | undefined;
  server.use(
    http.get("/studies/study-1/events", () => streamResponse()),
    http.post("/studies/study-1/messages", async ({ request }) => {
      sent = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({});
    }),
  );
  window.history.replaceState({ bootstrap: splitBootstrap }, "", "/studies/study-1");
  render(<App />);

  fireEvent.click(await screen.findByRole("button", { name: "Ask about this" }));

  expect(screen.getByText("Referencing: Canvas")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox", { name: "Ask a question or continue the lesson" }), {
    target: { value: "Explain this" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => expect(sent?.pinned_block_id).toBe("block-1"));
});

test("shows an Undo toast for a durable memory update", async () => {
  let undoneEventId: number | undefined;
  server.use(
    http.get("/studies/study-1/events", () =>
      new HttpResponse(
        'id: 3\nevent: memory.updated\ndata: {"protocol_version":2,"event_seq":3,"kind":"memory.updated","payload":{"action":"upsert","undo_event_id":41,"undoable":true,"note":{"observation":"Prefer concrete examples."}}}\n\n',
        { headers: { "Content-Type": "text/event-stream" } },
      ),
    ),
    http.post("/memory/events/:eventId/undo", ({ params }) => {
      undoneEventId = Number(params.eventId);
      return HttpResponse.json({
        event_id: undoneEventId,
        event_seq: 4,
        restored_note: null,
        already_undone: false,
      });
    }),
  );
  window.history.replaceState({ bootstrap }, "", "/studies/study-1");
  render(<App />);

  expect(await screen.findByText("Memory updated: Prefer concrete examples.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Undo" }));

  await waitFor(() => expect(undoneEventId).toBe(41));
  expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
});

test("chat-adopt hides Accept after the topic.updated restore, without starting the lesson", async () => {
  const plannedBootstrap: StudyRestore = {
    ...bootstrap,
    blocks: [
      {
        id: "plan-block",
        position: 0,
        type: "plan",
        revision: 1,
        status: "active",
        semantic_label: "Transaction foundations",
        payload: {
          plan_id: "plan-1",
          version: 1,
          status: "validated",
          title: "Transaction foundations",
          items: [
            {
              item_key: "foundation",
              title: "Foundation",
              objective: "Explain transaction boundaries.",
              status: "not_started",
            },
          ],
        },
        source_refs: [],
        degraded_from: null,
      },
    ],
  };
  const adoptedRestore: StudyRestore = {
    ...plannedBootstrap,
    stream_cursor: 3,
    action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }],
    topic: {
      id: "topic-1",
      name: "Databases",
      goal: "Understand transactions",
      current_plan_item_id: "item-1",
      current_item_title: "Foundation",
      current_item_covered: false,
      covered_item_count: 0,
      plan_item_count: 2,
    },
  };
  server.use(
    http.get("/library", () => HttpResponse.json({ topics: [], studies: [] })),
    http.get("/studies/study-1", () => HttpResponse.json(adoptedRestore)),
    http.get("/studies/study-1/events", () =>
      new HttpResponse(
        'id: 3\nevent: topic.updated\ndata: {"protocol_version":2,"event_seq":3,"kind":"topic.updated","payload":{"topic_id":"topic-1"}}\n\n',
        { headers: { "Content-Type": "text/event-stream" } },
      ),
    ),
  );
  window.history.replaceState({ bootstrap: plannedBootstrap }, "", "/studies/study-1");
  render(<App />);

  // Restore still serves payload.status = validated; hiding Accept is the topic on restore, not a
  // reducer write. Stay on the planning study: adopt does not start the lesson.
  expect(await screen.findByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
  expect(window.location.pathname).toBe("/studies/study-1");
});

test("accepts a visible plan and stays on the planning study, without starting the lesson", async () => {
  let accepted: Record<string, unknown> | undefined;
  let releaseAdoptedStream: (() => void) | undefined;
  const adoptedStreamReady = new Promise<void>((resolve) => {
    releaseAdoptedStream = resolve;
  });
  const plannedBootstrap: StudyRestore = {
    ...bootstrap,
    blocks: [
      {
        id: "plan-block",
        position: 0,
        type: "plan",
        revision: 1,
        status: "active",
        semantic_label: "Transaction foundations",
        payload: {
          plan_id: "plan-1",
          version: 1,
          status: "validated",
          title: "Transaction foundations",
          items: [
            {
              item_key: "foundation",
              title: "Foundation",
              objective: "Explain transaction boundaries.",
              status: "not_started",
            },
          ],
        },
        source_refs: [],
        degraded_from: null,
      },
    ],
  };
  const adoptedRestore: StudyRestore = {
    ...plannedBootstrap,
    stream_cursor: 3,
    action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }],
    topic: {
      id: "topic-1",
      name: "Databases",
      goal: "Understand transactions",
      current_plan_item_id: "item-1",
      current_item_title: "Foundation",
      current_item_covered: false,
      covered_item_count: 0,
      plan_item_count: 2,
    },
  };
  server.use(
    http.get("/library", () => HttpResponse.json({ topics: [], studies: [] })),
    http.get("/studies/study-1", () => HttpResponse.json(adoptedRestore)),
    http.get("/studies/study-1/events", async () => {
      await adoptedStreamReady;
      return new HttpResponse(
        'id: 3\nevent: topic.updated\ndata: {"protocol_version":2,"event_seq":3,"kind":"topic.updated","payload":{"topic_id":"topic-1"}}\n\n',
        { headers: { "Content-Type": "text/event-stream" } },
      );
    }),
    http.post("/plans/plan-1/accept", async ({ request }) => {
      accepted = (await request.json()) as Record<string, unknown>;
      releaseAdoptedStream?.();
      return HttpResponse.json({
        kind: "adoption_receipt",
        plan_id: "plan-1",
        version: 1,
        topic_id: "topic-1",
        study_id: "study-1",
        plan_item_id: null,
        event_seq: 3,
      });
    }),
  );
  window.history.replaceState({ bootstrap: plannedBootstrap }, "", "/studies/study-1");
  render(<App />);

  fireEvent.click(await screen.findByRole("button", { name: "Accept plan" }));

  await waitFor(() => expect(accepted).toEqual({ version: 1 }));
  expect(await screen.findByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
  expect(window.location.pathname).toBe("/studies/study-1");
});

test("opens the plan flyout from the study top bar and survives reload", async () => {
  const topicBootstrap: StudyRestore = {
    ...bootstrap,
    action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }],
    topic: {
      id: "topic-1",
      name: "Databases",
      goal: "Understand transactions",
      current_plan_item_id: "item-1",
      current_item_title: "Foundation",
      current_item_covered: false,
      covered_item_count: 0,
      plan_item_count: 2,
    },
  };
  server.use(
    http.get("/studies/study-1/events", () => streamResponse()),
    http.get("/topics/topic-1", () => HttpResponse.json(topicDashboard)),
  );
  window.history.replaceState({ bootstrap: topicBootstrap }, "", "/studies/study-1");
  const firstRender = render(<App />);

  expect(await screen.findByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "0/2 covered" }));
  expect(await screen.findByRole("dialog", { name: "Topic plan" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: /Open study.*Foundation/ })).toBeInTheDocument();
  firstRender.unmount();

  window.history.replaceState({ bootstrap: topicBootstrap }, "", "/studies/study-1");
  render(<App />);
  expect(await screen.findByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
});

test("a reload after the open study was deleted reaches the unavailable screen, not its creation snapshot", async () => {
  let restoreRequests = 0;
  server.use(
    http.get("*/studies/study-1", () => {
      restoreRequests += 1;
      return HttpResponse.json({ code: "not_found", message: "Study not found" }, { status: 404 });
    }),
    http.get("*/studies/study-1/events", () => new HttpResponse(null, { status: 404 })),
  );
  // The snapshot POST /studies returns: minted before the first run emits, so it claims a running run
  // and an empty canvas forever. history state outlives the page, which is what makes it a lie.
  window.history.replaceState({ bootstrap }, "", "/studies/study-1");

  const opened = render(<App />);
  expect(await screen.findByText("Your tutor is preparing the lesson…")).toBeInTheDocument();
  opened.unmount();

  render(<App />);

  expect(await screen.findByText("This study could not be opened")).toBeInTheDocument();
  expect(restoreRequests).toBeGreaterThan(0);
});

test("a send the deleted study can never accept leaves it, instead of offering a retry", async () => {
  server.use(
    http.get("*/studies/study-1/events", () => streamResponse()),
    http.post("*/studies/study-1/messages", () =>
      HttpResponse.json({ code: "not_found", message: "Study not found" }, { status: 404 }),
    ),
  );
  window.history.replaceState({ bootstrap }, "", "/studies/study-1");
  render(<App />);

  fireEvent.change(await screen.findByRole("textbox", { name: "Ask a question or continue the lesson" }), {
    target: { value: "does this still work?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  expect(await screen.findByText("This study could not be opened")).toBeInTheDocument();
  expect(screen.queryByRole("textbox", { name: "Ask a question or continue the lesson" })).toBeNull();
});

test("the skip target wraps each page's landmark instead of becoming a second one", async () => {
  window.history.replaceState({ bootstrap }, "", "/studies/study-1");
  render(<App />);
  await screen.findByRole("main", { name: "Study" });

  // The pages own the landmark: StudyShell, HomePage and TopicPage each render their own <main>.
  // The shell's skip target sits outside them and is a plain focusable div for that reason.
  const target = document.querySelector<HTMLElement>("#page-content");
  expect(target?.tagName).toBe("DIV");
  expect(target?.querySelector("main")).not.toBeNull();
  expect(document.querySelectorAll("main main")).toHaveLength(0);
});
