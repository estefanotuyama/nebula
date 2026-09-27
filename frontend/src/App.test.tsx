import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { SourceStatusView, StudyRestore, TopicDashboard } from "@/features/study/types";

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
  run_error: null,
  partial_chat: null,
  tool_activity: [],
  pending_jobs: [],
  action_chips: [],
  topic: null,
  sources: [],
  stream_cursor: 2,
};

const settledBootstrap: StudyRestore = { ...bootstrap, active_run: null };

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

  expect(screen.getByRole("heading", { name: "What would you like to learn?" })).toBeInTheDocument();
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

test.each([
  ["file-only", "", false],
  ["text plus file", "Read this deck", true],
] as const)("Home preserves %s creation without inventing a turn", async (_case, content, hasMessage) => {
  void _case;
  let submitted: { hasFile: boolean; message: string | null } | null = null;
  server.use(
    http.get("/library", () => HttpResponse.json({ topics: [], studies: [] })),
    http.post("/studies", async ({ request }) => {
      const form = await request.formData();
      submitted = {
        hasFile: form.has("file"),
        message: form.get("message")?.toString() ?? null,
      };
      return HttpResponse.json({
        ...settledBootstrap,
        messages: hasMessage
          ? [{ ...bootstrap.messages[0]!, content, attachments: [{ id: "source-1", filename: "deck.pdf", removed: false }] }]
          : [],
        sources: [{ id: "source-1", filename: "deck.pdf", status: "uploaded", error_code: null, page_count: null, scope: "study" }],
      }, { status: 201 });
    }),
    http.get("/studies/study-1/events", () => streamResponse()),
  );
  window.history.replaceState(null, "", "/");
  render(<App />);

  fireEvent.change(screen.getByLabelText("Attach a slide deck or PDF"), {
    target: { files: [new File(["deck"], "deck.pdf", { type: "application/pdf" })] },
  });
  if (hasMessage) {
    fireEvent.change(screen.getByRole("textbox", { name: "Ask a question or name a topic" }), {
      target: { value: content },
    });
  }
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => expect(submitted).not.toBeNull());
  expect(submitted).toEqual({ hasFile: true, message: hasMessage ? content : null });
  await screen.findByRole("main", { name: "Study" });
  if (hasMessage) {
    expect(screen.getByText("Read this deck", { selector: "article p" })).toBeInTheDocument();
  } else {
    expect(screen.queryByText("Read this deck", { selector: "article p" })).not.toBeInTheDocument();
  }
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

test("pins a canvas block into the message composer", async () => {
  const splitBootstrap: StudyRestore = {
    ...settledBootstrap,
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

test("chat-adopt hides Accept after the topic.updated restore, without starting the lesson", async () => {
  const planningSource: SourceStatusView = {
    id: "source-1",
    filename: "transactions.pdf",
    status: "ready",
    error_code: null,
    page_count: 8,
    scope: "study",
  };
  const plannedBootstrap: StudyRestore = {
    ...bootstrap,
    sources: [planningSource],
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
    sources: [{ ...planningSource, scope: "topic" }],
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

  expect(await screen.findByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Remove transactions.pdf · 8 pages" }));
  expect(screen.getByText(/Future lessons in this topic will stop using it/)).toBeInTheDocument();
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
  fireEvent.click(screen.getByRole("button", { name: "0 of 2 covered" }));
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
  window.history.replaceState({ bootstrap: settledBootstrap }, "", "/studies/study-1");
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

  const target = document.querySelector<HTMLElement>("#page-content");
  expect(target?.tagName).toBe("DIV");
  expect(target?.querySelector("main")).not.toBeNull();
  expect(document.querySelectorAll("main main")).toHaveLength(0);
});
