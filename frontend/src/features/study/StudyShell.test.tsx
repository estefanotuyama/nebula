import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";
import { stubScroller } from "@/test/scroll";
import type { StudyStreamState } from "@/lib/stream/state";

import { StudyShell } from "./StudyShell";
import { StudyContext, type StudyContextValue } from "./studyContext";
import type { CanvasBlock, InteractionProjection, SourceStatusView, TopicStripView } from "./types";

function textBlock(): CanvasBlock {
  return {
    id: "block-1",
    position: 0,
    type: "text",
    revision: 1,
    status: "active",
    semantic_label: "Text",
    payload: { content: "A concise explanation.", style: "lead" },
    source_refs: [],
    degraded_from: null,
  };
}

function streamState(blocks: CanvasBlock[], overrides: Partial<StudyStreamState> = {}): StudyStreamState {
  return {
    id: "study-1",
    title: "Transactions",
    language: "en",
    canvas_version: blocks.length,
    messages: [],
    blocks,
    interactions: [],
    active_run: null,
    queued_runs: [],
    partial_chat: null,
    tool_activity: [],
    pending_jobs: [],
    action_chips: [],
    topic: null,
    sources: [],
    cursor: 0,
    run_error: null,
    compaction_markers: [],
    ...overrides,
  };
}

function topicStrip(overrides: Partial<TopicStripView> = {}): TopicStripView {
  return {
    id: "topic-1",
    name: "Databases",
    goal: "Understand transactions",
    current_plan_item_id: "item-1",
    current_item_title: "Foundation",
    current_item_covered: false,
    covered_item_count: 0,
    plan_item_count: 2,
    ...overrides,
  };
}

function readySource(): SourceStatusView {
  return {
    id: "source-1",
    filename: "transactions.pdf",
    status: "ready",
    error_code: null,
    page_count: 12,
    scope: "study",
  };
}

function groundedBlock(): CanvasBlock {
  return {
    id: "block-2",
    position: 1,
    type: "text",
    revision: 1,
    status: "active",
    semantic_label: "Text",
    payload: { content: "Two-phase commit orders the writes.", style: "body" },
    source_refs: [{ source_id: "source-1", page_number: 4 }],
    degraded_from: null,
  };
}

function planBlock(): CanvasBlock {
  return {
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
  };
}

function analogyBlock(): CanvasBlock {
  return {
    id: "block-3",
    position: 2,
    type: "analogy",
    revision: 1,
    status: "active",
    semantic_label: "Analogy",
    payload: { title: "A relay race", base_domain: "Relay", target_domain: "Commit", mappings: [] },
    source_refs: [],
    degraded_from: null,
  };
}

function quizBlock(): CanvasBlock {
  return {
    id: "quiz-1",
    position: 0,
    type: "quiz",
    revision: 1,
    status: "active",
    semantic_label: "Quiz",
    payload: {
      question: "Which lock has one owner?",
      quiz_type: "multiple_choice",
      options: ["Mutex", "Semaphore"],
      explanation: "A mutex has one owner at a time.",
    },
    source_refs: [],
    degraded_from: null,
  };
}

function missedQuiz(blockId: string): InteractionProjection {
  return {
    event_id: "event-quiz-1",
    block_id: blockId,
    block_revision: 1,
    kind: "quiz_answer",
    state: {
      answered: true,
      answer: "Semaphore",
      correct: false,
      revealed: true,
      correct_answer: "Mutex",
    },
  };
}

function shell(state: StudyStreamState, overrides: Partial<StudyContextValue> = {}) {
  const value: StudyContextValue = {
    state,
    resyncError: null,
    pinnedBlock: null,
    pinBlock: () => undefined,
    clearPinnedBlock: () => undefined,
    sendMessage: () => Promise.resolve(),
    submitInteraction: () => Promise.resolve(),
    acceptPlan: () => Promise.reject(new Error("unused in layout tests")),
    ...overrides,
  };
  return (
    <QueryClientProvider client={new QueryClient()}>
      <StudyContext.Provider value={value}>
        <StudyShell />
      </StudyContext.Provider>
    </QueryClientProvider>
  );
}

function chatRail(): HTMLElement {
  const rail = screen.getByRole("region", { name: "Tutor conversation" }).parentElement;
  if (!(rail instanceof HTMLElement)) {
    throw new Error("chat rail wrapper missing");
  }
  return rail;
}

function stubSplitWidth(width: number): void {
  const layout = chatRail().parentElement;
  if (!(layout instanceof HTMLElement)) {
    throw new Error("split row missing");
  }
  layout.getBoundingClientRect = () => new DOMRect(0, 0, width, 800);
}

function pointerAt(type: string, clientX: number): MouseEvent {
  return new MouseEvent(type, { bubbles: true, cancelable: true, clientX });
}

function canvasScroller(): HTMLElement {
  const pane = screen.getByRole("region", { name: "Lesson canvas" }).parentElement;
  if (!(pane instanceof HTMLElement)) {
    throw new Error("canvas scroll pane missing");
  }
  return pane;
}

function sequentialStops(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>("a[href], button, input, textarea, select, [tabindex]")].filter(
    (element) => element.tabIndex >= 0 && !element.hasAttribute("disabled"),
  );
}

// jsdom has no layout; place each block's wrapper so the canvas can find where new blocks start.
function placeBlocks(tops: number[]): void {
  const place = (node: HTMLElement) =>
    [...canvasScroller().querySelectorAll("[data-segment-block]")].indexOf(node);
  vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function (this: HTMLElement) {
    return tops[place(this)] ?? 0;
  });
  vi.spyOn(HTMLElement.prototype, "offsetParent", "get").mockImplementation(function (this: HTMLElement) {
    return place(this) < 0 ? null : canvasScroller();
  });
}

function stubBlockInView(pane: HTMLElement, blockId: string): void {
  const node = pane.querySelector(`[data-block-id="${CSS.escape(blockId)}"]`);
  if (!(node instanceof HTMLElement)) {
    throw new Error(`block ${blockId} missing`);
  }
  pane.getBoundingClientRect = () => new DOMRect(0, 0, 800, 852);
  node.getBoundingClientRect = () => new DOMRect(0, 400, 800, 300);
}

test("the conversation precedes the canvas in document order", () => {
  render(shell(streamState([textBlock()])));

  const canvas = screen.getByRole("region", { name: "Lesson canvas" });
  const rail = screen.getByRole("region", { name: "Tutor conversation" });
  expect(rail.compareDocumentPosition(canvas) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("dragging the divider toward the canvas widens the chat rail", async () => {
  try {
    render(shell(streamState([textBlock()])));
    stubSplitWidth(1000);
    const divider = screen.getByRole("separator", { name: "Resize chat rail" });

    fireEvent(divider, pointerAt("pointerdown", 450));
    await waitFor(() => {
      expect(chatRail().style.width).toBe("45%");
    });

    fireEvent(window, pointerAt("pointermove", 480));
    await waitFor(() => {
      expect(chatRail().style.width).toBe("48%");
    });

    fireEvent(window, pointerAt("pointermove", 300));
    await waitFor(() => {
      expect(chatRail().style.width).toBe("30%");
    });

    fireEvent(window, pointerAt("pointerup", 300));
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});

test("dragging the divider does not select the lesson text", () => {
  try {
    render(shell(streamState([textBlock()])));
    stubSplitWidth(1000);
    const divider = screen.getByRole("separator", { name: "Resize chat rail" });

    const down = pointerAt("pointerdown", 450);
    fireEvent(divider, down);
    expect(down.defaultPrevented).toBe(true);

    const move = pointerAt("pointermove", 480);
    fireEvent(window, move);
    expect(move.defaultPrevented).toBe(true);

    fireEvent(window, pointerAt("pointerup", 480));
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});

test("study opened with blocks rests at the persisted rail width", async () => {
  window.localStorage.setItem("nebula.study.rail-width", "25");
  try {
    render(shell(streamState([textBlock()])));
    await waitFor(() => {
      expect(chatRail().style.width).toBe("25%");
    });
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});

test("absent or invalid stored rail width falls back to the 35% default", async () => {
  window.localStorage.removeItem("nebula.study.rail-width");
  const { unmount } = render(shell(streamState([textBlock()])));
  await waitFor(() => {
    expect(chatRail().style.width).toBe("35%");
  });
  unmount();

  window.localStorage.setItem("nebula.study.rail-width", "not-a-number");
  try {
    render(shell(streamState([textBlock()])));
    await waitFor(() => {
      expect(chatRail().style.width).toBe("35%");
    });
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});

test("shows the send-a-message empty state when the canvas has no blocks and no run", () => {
  render(shell(streamState([])));
  expect(screen.queryByRole("region", { name: "Lesson canvas" })).not.toBeInTheDocument();
  expect(
    screen.getByText("Send a message to begin. The canvas fills as the lesson unfolds."),
  ).toBeInTheDocument();
});

test("the study is named once in the chrome, not once per pane", () => {
  render(shell(streamState([textBlock()])));

  expect(screen.getAllByText("Transactions")).toHaveLength(1);
});

test("the empty canvas adds no title of its own, placeholder included", () => {
  render(shell(streamState([])));

  expect(screen.getAllByText("Transactions")).toHaveLength(1);
  expect(
    screen.getByText("Send a message to begin. The canvas fills as the lesson unfolds."),
  ).toBeInTheDocument();
});

test("shows the preparing empty state when a run is active before any blocks", () => {
  render(
    shell(
      streamState([], {
        active_run: {
          id: "run-1",
          run_seq: 1,
          trigger: "lesson_start",
          status: "running",
          started_at: null,
        },
      }),
    ),
  );
  expect(screen.getByText("Your tutor is preparing the lesson…")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Thinking");
});

test("names the running tool in the same header that carried the wait", () => {
  render(
    shell(
      streamState([], {
        active_run: {
          id: "run-1",
          run_seq: 1,
          trigger: "message",
          status: "running",
          started_at: null,
        },
        partial_chat: {
          run_id: "run-1",
          text: "",
          through_offset: 0,
          phase: "tool",
        },
        tool_activity: [
          {
            run_id: "run-1",
            steps: [{ event_seq: 2, tool_name: "compose_canvas" }],
          },
        ],
      }),
    ),
  );

  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(screen.getByRole("status")).toHaveTextContent("Building the canvas");
});

test("binds restored tool activity to its assistant turn", () => {
  render(
    shell(
      streamState([textBlock()], {
        messages: [
          {
            id: "message-1",
            seq: 1,
            run_id: "run-1",
            role: "assistant",
            content: "Here is the lesson.",
            pinned_block_id: null,
            created_at: "2026-07-19T12:00:00Z",
          },
        ],
        tool_activity: [
          {
            run_id: "run-1",
            steps: [{ event_seq: 2, tool_name: "compose_canvas" }],
          },
        ],
      }),
    ),
  );

  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
  expect(screen.getByText("Here is the lesson.")).toBeInTheDocument();
});

test("a reader partway through the lesson is left alone, and told the lesson grew", () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 750, 6851);
  rerender(shell(streamState([textBlock()])));
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();

  placeBlocks([32, 6843]);
  canvas.height = 7448;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  expect(canvas.top).toBe(0);
  expect(screen.getByRole("button", { name: "Jump to latest" })).toBeInTheDocument();
});

test("the canvas control takes the learner to the new blocks and then stops offering", () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 750, 6851);
  rerender(shell(streamState([textBlock()])));
  placeBlocks([32, 6843]);
  canvas.height = 7448;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  fireEvent.click(screen.getByRole("button", { name: "Jump to latest" }));

  expect(canvas.top).toBe(6698);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("Accept plan is offered on a validated plan that is not yet a Topic", () => {
  render(shell(streamState([planBlock()])));
  expect(screen.getByRole("button", { name: "Accept plan" })).toBeInTheDocument();
});

test("Accept plan is gone once the plan is a Topic, and the rail chip is the next step", () => {
  render(
    shell(
      streamState([planBlock()], {
        topic: topicStrip(),
        action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }],
      }),
    ),
  );
  expect(screen.queryByRole("button", { name: "Accept plan" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Start first lesson" })).toBeInTheDocument();
});

test("an open-lesson chip is a door to that study, not another start", () => {
  let started = false;
  server.use(
    http.post("/topics/:topicId/lessons", () => {
      started = true;
      return HttpResponse.json({
        kind: "lesson_launch",
        topic_id: "topic-1",
        study_id: "study-3",
        plan_item_id: "item-2",
        run_id: "run-3",
        route: "/studies/study-3",
      });
    }),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  render(
    shell(
      streamState([], {
        action_chips: [{ kind: "open_lesson", label: "Open Application", target_id: "study-2" }],
      }),
    ),
  );

  fireEvent.click(screen.getByRole("button", { name: "Open Application" }));

  expect(window.location.pathname).toBe("/studies/study-2");
  expect(started).toBe(false);
});

test("a failed first-lesson launch stays inline and retries with the same request id", async () => {
  const requestIds: string[] = [];
  server.use(http.post("/topics/topic-1/lessons", async ({ request }) => {
    const body = await request.json() as { client_request_id: string };
    requestIds.push(body.client_request_id);
    return requestIds.length === 1
      ? HttpResponse.json({ message: "offline" }, { status: 503 })
      : HttpResponse.json({ kind: "lesson_launch", topic_id: "topic-1", study_id: "study-3", plan_item_id: "item-1", run_id: "run-3", route: "/studies/study-3" });
  }));
  window.history.replaceState(null, "", "/studies/study-1");
  render(shell(streamState([], {
    action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }],
  })));

  fireEvent.click(screen.getByRole("button", { name: "Start first lesson" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The lesson could not be started. Try again.");
  expect(window.location.pathname).toBe("/studies/study-1");
  fireEvent.click(screen.getByRole("button", { name: "Start first lesson" }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-3"));
  expect(requestIds).toHaveLength(2);
  expect(requestIds[0]).toBe(requestIds[1]);
});

test("hides the coverage caption when the topic has no plan items", () => {
  render(shell(streamState([textBlock()], { topic: topicStrip({ plan_item_count: 0, covered_item_count: 0 }) })));
  expect(screen.queryByText(/covered/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Open topic plan" })).toBeInTheDocument();
});

test("breadcrumb links to the topic page", () => {
  window.history.replaceState(null, "", "/studies/study-1");
  render(shell(streamState([textBlock()], { topic: topicStrip() })));
  fireEvent.click(screen.getByRole("button", { name: "Databases" }));
  expect(window.location.pathname).toBe("/topics/topic-1");
});

test("coverage caption opens the plan flyout", async () => {
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json({
        id: "topic-1",
        name: "Databases",
        goal: "Understand transactions",
        accepted_plan: {
          id: "plan-1",
          version: 1,
          title: "Transaction foundations",
          overview: "Build foundations first.",
          items: [
            {
              id: "item-1",
              item_key: "foundation",
              title: "Foundation",
              objective: "Explain boundaries.",
              prerequisites: [],
              page_ranges: [],
              state: "in_progress",
              study_id: "study-1",
              has_canvas: true,
            },
          ],
        },
        next_plan_item_id: "item-1",
        studies: [],
      }),
    ),
  );
  render(shell(streamState([textBlock()], { topic: topicStrip() })));

  fireEvent.click(screen.getByRole("button", { name: "0 of 2 covered" }));
  expect(await screen.findByRole("dialog", { name: "Topic plan" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: /Open study.*Foundation/ })).toBeInTheDocument();
});


test("a sourced study offers quiet, keyboard-reachable citation inspection", () => {
  render(shell(streamState([groundedBlock()], { sources: [readySource()] })));

  const citations = screen.getByRole("button", { name: "Citations", pressed: false });
  expect(citations).toBeInTheDocument();
  citations.focus();
  expect(citations).toHaveFocus();
  expect(screen.queryByText(/Grounded in \d+ sources?/)).not.toBeInTheDocument();
  expect(screen.queryByText("From transactions.pdf, page 4")).not.toBeInTheDocument();
});

test("an attached source the lesson never cites does not count as grounding", () => {
  render(shell(streamState([textBlock()], { sources: [readySource()] })));

  expect(screen.queryByRole("button", { name: "Citations" })).not.toBeInTheDocument();
  expect(screen.queryByText("From the tutor\u2019s own knowledge")).not.toBeInTheDocument();
});

test("a study with no citations adds no provenance chrome", () => {
  render(shell(streamState([textBlock()])));

  expect(screen.queryByText("From the tutor\u2019s own knowledge")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Citations" })).not.toBeInTheDocument();
});

test("an empty study claims no provenance", () => {
  render(shell(streamState([], { title: "Untitled study" })));

  expect(screen.queryByText("From the tutor\u2019s own knowledge")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Citations" })).not.toBeInTheDocument();
});

test("the lens is off at rest, so no block carries provenance", () => {
  render(shell(streamState([groundedBlock(), textBlock()], { sources: [readySource()] })));

  expect(
    screen.getByRole("button", { name: "Citations", pressed: false }),
  ).toBeInTheDocument();
  expect(screen.queryByText("From transactions.pdf, page 4")).not.toBeInTheDocument();
  expect(screen.queryByText("From the tutor\u2019s own knowledge")).not.toBeInTheDocument();
});

test("the lens marks every block, source-derived and tutor-written alike", () => {
  render(
    shell(
      streamState([groundedBlock(), textBlock(), analogyBlock()], { sources: [readySource()] }),
    ),
  );

  fireEvent.click(screen.getByRole("button", { name: "Citations" }));

  expect(screen.getByText("From transactions.pdf, page 4")).toBeInTheDocument();
  expect(screen.getByText("From the tutor\u2019s own knowledge")).toBeInTheDocument();
  expect(screen.getByText("Made by the tutor to explain")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Citations", pressed: true }),
  ).toBeInTheDocument();
});

test("the canvas stops telling you to send a message once you have sent one", () => {
  render(
    shell(
      streamState([], {
        messages: [
          {
            id: "message-1",
            seq: 1,
            run_id: null,
            role: "user",
            content: "Teach me commit ordering",
            pinned_block_id: null,
            created_at: "2026-08-20T10:00:00Z",
          },
        ],
      }),
    ),
  );

  expect(screen.queryByText(/Send a message to begin/)).not.toBeInTheDocument();
  expect(screen.getByText("The canvas fills as the lesson unfolds.")).toBeInTheDocument();
});

test("a covered lesson with an empty canvas does not invite a beginning", () => {
  render(
    shell(
      streamState([], {
        title: "The anomalies isolation exists to prevent",
        topic: topicStrip({ current_item_covered: true }),
      }),
    ),
  );

  expect(screen.queryByText(/Send a message to begin/)).not.toBeInTheDocument();
  expect(screen.getByText("This lesson is covered, but the canvas is empty.")).toBeInTheDocument();
});

test("the plan flyout is modal, keeps focus, and gives it back", async () => {
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json({
        id: "topic-1",
        name: "Databases",
        goal: "Understand transactions",
        accepted_plan: null,
        next_plan_item_id: null,
        studies: [],
      }),
    ),
  );
  render(shell(streamState([textBlock()], { topic: topicStrip() })));

  const opener = screen.getByRole("button", { name: "0 of 2 covered" });
  // jsdom does not apply the browser's click-to-focus behavior.
  opener.focus();
  fireEvent.click(opener);

  const flyout = await screen.findByRole("dialog", { name: "Topic plan" });
  expect(flyout).toHaveAttribute("aria-modal", "true");
  expect(flyout).toContainElement(document.activeElement as HTMLElement);

  const close = screen.getByRole("button", { name: "Close topic plan" });
  const dashboard = screen.getByRole("button", { name: "Open topic dashboard" });
  dashboard.focus();
  fireEvent.keyDown(document, { key: "Tab" });
  expect(close).toHaveFocus();

  fireEvent.keyDown(window, { key: "Escape" });
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(opener).toHaveFocus();
});

test("the resize separator reports its width and moves on the arrow keys", async () => {
  try {
    render(shell(streamState([textBlock()])));
    const divider = screen.getByRole("separator", { name: "Resize chat rail" });

    expect(divider).toHaveAttribute("aria-orientation", "vertical");
    expect(divider).toHaveAttribute("aria-valuemin", "25");
    expect(divider).toHaveAttribute("aria-valuemax", "50");
    expect(divider).toHaveAttribute("aria-valuenow", "35");

    fireEvent.keyDown(divider, { key: "ArrowRight" });
    await waitFor(() => expect(chatRail().style.width).toBe("36%"));
    expect(divider).toHaveAttribute("aria-valuenow", "36");

    fireEvent.keyDown(divider, { key: "ArrowLeft" });
    await waitFor(() => expect(chatRail().style.width).toBe("35%"));

    fireEvent.keyDown(divider, { key: "Home" });
    await waitFor(() => expect(chatRail().style.width).toBe("25%"));
    expect(divider).toHaveAttribute("aria-valuenow", "25");

    fireEvent.keyDown(divider, { key: "End" });
    await waitFor(() => expect(chatRail().style.width).toBe("50%"));
    expect(divider).toHaveAttribute("aria-valuenow", "50");
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});

test("the canvas opens at the top of the lesson and then follows from its own bottom edge", async () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 852, 5881);
  rerender(shell(streamState([textBlock()])));

  expect(canvas.top).toBe(0);

  canvas.top = 5029;
  placeBlocks([32, 5873]);
  canvas.height = 6487;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  await waitFor(() => expect(canvas.top).toBe(5635));
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("a graded quiz at the bottom stays on screen when the tutor appends", () => {
  const quiz = quizBlock();
  const interaction = missedQuiz(quiz.id);
  const { rerender } = render(shell(streamState([quiz])));
  const canvas = stubScroller(canvasScroller(), 852, 5881);
  rerender(shell(streamState([quiz])));

  canvas.top = 5029;
  stubBlockInView(canvasScroller(), quiz.id);
  canvas.height = 6487;
  rerender(
    shell(streamState([quiz, groundedBlock()], { interactions: [interaction] })),
  );

  expect(screen.getByText("Not quite")).toBeInTheDocument();
  expect(screen.getByText("A mutex has one owner at a time.")).toBeInTheDocument();
  expect(canvas.top).toBe(5029);
  expect(screen.getByRole("button", { name: "Jump to latest" })).toBeInTheDocument();
});

test("a graded quiz at the bottom does not raise Jump to latest for its own verdict", () => {
  const quiz = quizBlock();
  const interaction = missedQuiz(quiz.id);
  const { rerender } = render(shell(streamState([quiz])));
  const canvas = stubScroller(canvasScroller(), 852, 5881);
  rerender(shell(streamState([quiz])));

  canvas.top = 5029;
  stubBlockInView(canvasScroller(), quiz.id);
  canvas.height = 5941;
  rerender(shell(streamState([quiz], { interactions: [interaction] })));

  expect(screen.getByText("Not quite")).toBeInTheDocument();
  expect(screen.getByText("A mutex has one owner at a time.")).toBeInTheDocument();
  expect(canvas.top).toBe(5029);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("the canvas scroll region is in the tab order", () => {
  render(shell(streamState([textBlock()])));

  const scroller = canvasScroller();
  expect(scroller).toHaveAttribute("tabindex", "0");
  expect(scroller).toHaveAttribute("id", "study-canvas");
  expect(screen.getAllByRole("button", { name: "Ask about this" }).length).toBeGreaterThan(0);

  scroller.focus();
  expect(scroller).toHaveFocus();
});

test("Ask about this is not a sequential stop ahead of Check", () => {
  render(shell(streamState([textBlock(), { ...quizBlock(), id: "quiz-1", position: 1 }])));

  const pins = screen.getAllByRole("button", { name: "Ask about this" });
  expect(pins.length).toBe(2);
  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  const check = screen.getByRole("button", { name: "Check" });
  const mutex = screen.getByRole("radio", { name: "Mutex" });
  const stops = sequentialStops();

  for (const pin of pins) {
    expect(pin).toHaveAttribute("tabindex", "-1");
    expect(stops).not.toContain(pin);
  }
  const canvasAt = stops.indexOf(canvasScroller());
  expect(canvasAt).toBeGreaterThanOrEqual(0);
  expect(stops.indexOf(mutex)).toBeGreaterThan(canvasAt);
  expect(stops.indexOf(check)).toBeGreaterThan(stops.indexOf(mutex));
});

test("Left/Right from the canvas pane reaches Ask about this", () => {
  render(shell(streamState([textBlock(), groundedBlock()])));

  const scroller = canvasScroller();
  const pins = screen.getAllByRole("button", { name: "Ask about this" });
  scroller.focus();
  fireEvent.keyDown(scroller, { key: "ArrowRight" });
  expect(pins[0]).toHaveFocus();
  fireEvent.keyDown(pins[0], { key: "ArrowRight" });
  expect(pins[1]).toHaveFocus();
  fireEvent.keyDown(pins[1], { key: "ArrowLeft" });
  expect(pins[0]).toHaveFocus();
});

test("Skip to canvas is the study route's first stop", () => {
  render(shell(streamState([textBlock()])));

  const skip = screen.getByRole("link", { name: "Skip to canvas" });
  expect(sequentialStops()[0]).toBe(skip);
  expect(skip.getAttribute("href")).toBe("#study-canvas");
  expect(canvasScroller().tabIndex).toBe(0);
});

test("pinning a block does not show Jump to latest when the canvas did not grow", () => {
  const block = textBlock();
  const view = (pinned: CanvasBlock | null) =>
    shell(
      streamState([block], {
        messages: [
          {
            id: "message-1",
            seq: 1,
            run_id: "run-1",
            role: "assistant",
            content: "Here is the lesson.",
            pinned_block_id: null,
            created_at: "2026-07-19T12:00:00Z",
          },
        ],
      }),
      { pinnedBlock: pinned },
    );
  const { rerender } = render(view(null));
  const canvas = stubScroller(canvasScroller(), 852, 5881);
  rerender(view(null));
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();

  canvas.height = 5920;
  rerender(view(block));
  canvas.height = 5881;
  rerender(view(block));

  expect(screen.getByText("Referencing: Text")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("pinning a block puts the caret in the composer", () => {
  render(
    shell(
      streamState([textBlock()], {
        messages: [
          {
            id: "message-1",
            seq: 1,
            run_id: "run-1",
            role: "assistant",
            content: "Here is the lesson.",
            pinned_block_id: null,
            created_at: "2026-07-19T12:00:00Z",
          },
        ],
      }),
    ),
  );
  const composer = screen.getByRole("textbox", { name: "Ask a question or continue the lesson" });
  expect(composer).not.toHaveFocus();

  fireEvent.click(screen.getAllByRole("button", { name: "Ask about this" })[0]);

  expect(composer).toHaveFocus();
});

afterEach(() => vi.restoreAllMocks());
