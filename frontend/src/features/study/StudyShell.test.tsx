import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
    memoryUndo: null,
    compactionNotice: null,
    dismissCompactionNotice: () => undefined,
    dismissMemoryUndo: () => undefined,
    pinBlock: () => undefined,
    clearPinnedBlock: () => undefined,
    sendMessage: () => Promise.resolve(),
    submitInteraction: () => Promise.resolve(),
    acceptPlan: () => Promise.reject(new Error("unused in layout tests")),
    undoMemory: () => Promise.resolve(),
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

// jsdom does no layout: the split row measures as zero-width, and PointerEvent does not exist.
// A stubbed rect plus a cancelable MouseEvent carrying clientX is enough for the handler under test.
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

function stubBlockInView(pane: HTMLElement, blockId: string): void {
  const node = pane.querySelector(`[data-block-id="${CSS.escape(blockId)}"]`);
  if (!(node instanceof HTMLElement)) {
    throw new Error(`block ${blockId} missing`);
  }
  pane.getBoundingClientRect = () => new DOMRect(0, 0, 800, 852);
  node.getBoundingClientRect = () => new DOMRect(0, 400, 800, 300);
}

test("renders the split layout with the chat rail left of the canvas", () => {
  render(shell(streamState([textBlock()])));

  const study = screen.getByRole("main", { name: "Study" });
  expect(study).not.toHaveAttribute("data-phase");
  expect(study).toHaveClass("h-dvh", "overflow-hidden");

  const canvas = screen.getByRole("region", { name: "Lesson canvas" });
  const rail = screen.getByRole("region", { name: "Tutor conversation" });
  expect(rail.compareDocumentPosition(canvas) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("the resize separator has a quiet discoverable grab mark", () => {
  render(shell(streamState([textBlock()])));

  const divider = screen.getByRole("separator", { name: "Resize chat rail" });
  const mark = screen.getByTestId("rail-resize-grab-mark");
  expect(divider).toContainElement(mark);
  expect(mark).toHaveClass(
    "opacity-0",
    "group-hover:opacity-100",
    "group-focus-visible:opacity-100",
  );
  expect(mark).not.toHaveClass("transition-opacity");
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
  // startResize never cancelled the pointer, so the browser treated the drag as a text
  // selection that started on the splitter and ran across the canvas, and the highlight
  // survived pointerup. jsdom will not paint that range; it will say whether the default
  // was prevented, which is what stops the browser from creating it.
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

test("floors the chat rail at the width its composer needs", () => {
  render(shell(streamState([textBlock()])));
  expect(chatRail()).toHaveClass("min-w-[min(21.25rem,50%)]");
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

  // Regression: a canvas-pane header carried the title too, and the justification was that it
  // survives scrolling -- but the top bar persists as well. Measured in a browser at 1200px of
  // scroll, both showed the identical string 14px apart. The lesson's own opening heading names
  // the canvas; that is what the compose brief's heading constraint guarantees.
  expect(screen.getAllByText("Transactions")).toHaveLength(1);
});

test("the empty canvas adds no title of its own, placeholder included", () => {
  render(shell(streamState([])));

  // The top bar still names the study -- that is navigation. What the empty canvas must not do is
  // repeat it, because before the first composition the title is still "Untitled study", and the
  // old empty state rendered it at serif 24px as the largest thing on screen for the whole wait.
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

  // One header for the whole run: the wait, the reasoning and the tool call are the same element
  // changing what it says, not three widgets replacing each other.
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

test("renders the compaction notice when the study has been condensed", () => {
  render(
    shell(streamState([textBlock()]), {
      compactionNotice: "Condensed the earlier conversation. The full transcript is untouched.",
    }),
  );
  expect(
    screen.getByText("Condensed the earlier conversation. The full transcript is untouched."),
  ).toBeInTheDocument();
});

// Measured in a browser at 1280x800 before the fix, on a canvas nine screens tall pinned at its
// exact maximum scroll: one turn took its scrollHeight 6851 -> 7448 while scrollTop stayed at
// 6098.5, so 597px of new lesson landed below the fold with nothing on screen saying so.
test("a reader partway through the lesson is left alone, and told the lesson grew", () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 750, 6851);
  rerender(shell(streamState([textBlock()])));
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();

  canvas.height = 7448;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  // A lesson is a document: a reader mid-document is never yanked. See the test below for the end.
  expect(canvas.top).toBe(0);
  expect(screen.getByRole("button", { name: "Jump to latest" })).toBeInTheDocument();
});

test("the canvas control takes the learner to the new blocks and then stops offering", () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 750, 6851);
  rerender(shell(streamState([textBlock()])));
  canvas.height = 7448;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  fireEvent.click(screen.getByRole("button", { name: "Jump to latest" }));

  expect(canvas.top).toBe(6698);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

// Its two siblings in this file get this right: the delete toast lapses at 8s and the compaction
// notice at 6s with an x as well. This one was cleared only by the undo handler, so a learner who
// did not want to undo watched it sit over the canvas through two further complete turns.
test("the memory toast can be dismissed", () => {
  const dismiss = vi.fn();
  render(
    shell(streamState([textBlock()]), {
      memoryUndo: { eventId: 7, observation: "Prefers worked examples" },
      dismissMemoryUndo: dismiss,
    }),
  );

  fireEvent.click(screen.getByRole("button", { name: "Dismiss memory update" }));

  expect(dismiss).toHaveBeenCalled();
});

test("the memory toast also lapses on its own, like the undo toast it copies", () => {
  vi.useFakeTimers();
  try {
    const dismiss = vi.fn();
    render(
      shell(streamState([textBlock()]), {
        memoryUndo: { eventId: 7, observation: "Prefers worked examples" },
        dismissMemoryUndo: dismiss,
      }),
    );

    act(() => vi.advanceTimersByTime(8_000));

    expect(dismiss).toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
  }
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

  fireEvent.click(screen.getByRole("button", { name: "0/2 covered" }));
  expect(await screen.findByRole("dialog", { name: "Topic plan" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: /Open study.*Foundation/ })).toBeInTheDocument();
});


test("a standalone study names the sources its lesson is grounded in", () => {
  // The top bar's right side is empty on a standalone study today, which is where the resting
  // canvas-level provenance mark goes.
  render(shell(streamState([groundedBlock()], { sources: [readySource()] })));

  expect(
    screen.getByRole("button", { name: "Grounded in 1 source", pressed: false }),
  ).toBeInTheDocument();
});

test("an attached source the lesson never cites does not count as grounding", () => {
  // Measured in a browser: a study with a parsed deck whose blocks cite nothing read
  // "Grounded in 1 source" while the lens labelled every block "From the tutor's own knowledge".
  // An always-on claim the on-demand detail contradicts is the one failure this surface exists to
  // prevent, so the mark counts what the canvas cites, never what happens to be attached.
  render(shell(streamState([textBlock()], { sources: [readySource()] })));

  expect(screen.queryByRole("button", { name: /Grounded in/ })).not.toBeInTheDocument();
  expect(screen.getByText("From the tutor\u2019s own knowledge")).toBeInTheDocument();
});

test("a study with no sources states its origin and offers no lens", () => {
  render(shell(streamState([textBlock()])));

  // With nothing grounded a lens would answer identically for every block, which marks nothing.
  expect(screen.getByText("From the tutor\u2019s own knowledge")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Grounded in/ })).not.toBeInTheDocument();
});

test("an empty study claims no provenance", () => {
  // Zero cited sources used to read as "From the tutor's own knowledge" even with no blocks.
  // That is a statement about content that is not there.
  render(shell(streamState([], { title: "Untitled study" })));

  expect(screen.queryByText("From the tutor\u2019s own knowledge")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Grounded in/ })).not.toBeInTheDocument();
});

test("the lens is off at rest, so no block carries provenance", () => {
  render(shell(streamState([groundedBlock(), textBlock()], { sources: [readySource()] })));

  expect(
    screen.getByRole("button", { name: "Grounded in 1 source", pressed: false }),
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

  fireEvent.click(screen.getByRole("button", { name: "Grounded in 1 source" }));

  expect(screen.getByText("From transactions.pdf, page 4")).toBeInTheDocument();
  // Total coverage is the load-bearing property: a lens that stays silent about the blocks the
  // tutor wrote leaves that silence unreadable.
  expect(screen.getByText("From the tutor\u2019s own knowledge")).toBeInTheDocument();
  // Block type already encodes intent, so an unsourced analogy must not read as a gap.
  expect(screen.getByText("Made by the tutor to explain")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Grounded in 1 source", pressed: true }),
  ).toBeInTheDocument();
});

test("the canvas stops telling you to send a message once you have sent one", () => {
  // The empty state keyed off blocks.length alone, so a study where the learner had already
  // spoken told them to do the thing they had just done.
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

// The flyout covers the canvas and the rail but was a plain <aside>: no dialog role, no focus move,
// no trap, and no restore, so Tab walked the covered content.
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

  const opener = screen.getByRole("button", { name: "0/2 covered" });
  // jsdom's click does not focus the control the way a browser's does.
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
  // A focusable role="separator" is the ARIA window splitter: it owes both a value and arrow-key
  // operation. It had neither, so it was a tab stop that announced an adjustable thing that could
  // not be adjusted, and pane width was mouse-only.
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

// The document rule protects a reading position, and at the end of the document there is none to
// protect. Measured at 1440x900 with the canvas pinned exactly at its bottom (scrollTop 5029,
// scrollHeight 5881, clientHeight 852): one turn took scrollHeight to 6487 and left scrollTop at
// 5029, i.e. 606px of new teaching below the fold and a pill to go and get it, for a learner who had
// not moved. useFollowLatest already implements the band check; the canvas switched it off outright.
test("the canvas opens at the top of the lesson and then follows from its own bottom edge", () => {
  const { rerender } = render(shell(streamState([textBlock()])));
  const canvas = stubScroller(canvasScroller(), 852, 5881);
  rerender(shell(streamState([textBlock()])));

  // A document opens at its beginning; only a transcript opens at its end.
  expect(canvas.top).toBe(0);

  canvas.top = 5029;
  canvas.height = 6487;
  rerender(shell(streamState([textBlock(), groundedBlock()])));

  expect(canvas.top).toBe(5635);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

// Missing a closed quiz is supposed to invoke the tutor. The harm is scroll: the learner is at the
// bottom, the verdict paints in place, compose appends, follow pins to the new bottom, and the
// graded quiz leaves the viewport with no Jump to latest (follow succeeded). UX.md §7.4: the
// answered quiz keeps the answer and explanation on screen. Same geometry as the test above.
//
// Grade and compose can land in one update: the verdict is taller than the form, and the run
// Check starts can append in the same turn as interaction.recorded. A hold that waits for a
// layout effect, or that requires the pane to still be at the bottom after the verdict, lets
// follow-latest win that render.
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

// Check itself must not grow the worksheet (UX.md §7.4). The hold that keeps a later
// append from chasing the grade used to announce Jump for the verdict's own ~60px of in-place
// growth, covering the explanation.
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

// Overflow without a tab stop is pointer-only. Gutter pins leave the sequential walk; Page Down
// still has to land on the scroller itself. jsdom does not move scrollTop on Arrow/Page keys, so
// this asserts the mechanism.
test("the canvas scroll region is in the tab order", () => {
  render(shell(streamState([textBlock()])));

  const scroller = canvasScroller();
  expect(scroller).toHaveClass("overflow-y-auto");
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

// Pinning re-renders the canvas without appending. Motion layout="position" can spike
// scrollHeight for a frame; the equal-height path used to leave Jump to latest up on a
// restored lesson that did not grow (UX.md §7.4).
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

// The composer already accepts a focus signal, wired to the sidebar's "New study" and to nothing
// else. Pinning a block puts a chip in the composer and left the caret wherever it was, so every use
// of the canvas's one gutter action cost a second, unprompted click to start typing.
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

test("the memory toast waits while the learner is reaching for its undo", () => {
  vi.useFakeTimers();
  try {
    const dismiss = vi.fn();
    render(
      shell(streamState([textBlock()]), {
        memoryUndo: { eventId: 7, observation: "Prefers worked examples" },
        dismissMemoryUndo: dismiss,
      }),
    );
    // The delete toast already holds for a keyboard user standing on it. A pointer crossing the
    // toast is the same reach, and neither toast held for it.
    fireEvent.mouseEnter(screen.getByText("Memory updated: Prefers worked examples").closest("aside")!);

    act(() => vi.advanceTimersByTime(20_000));

    expect(dismiss).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
  }
});
