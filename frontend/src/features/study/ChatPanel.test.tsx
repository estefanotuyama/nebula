import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";
import { stubScroller } from "@/test/scroll";

import { HttpError } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";

import { ChatPanel } from "./ChatPanel";
import type {
  CanvasBlock,
  RunView,
  SourceScope,
  SourceStatusView,
  StudyMessage,
  TopicStripView,
} from "./types";

function taughtBlock(): CanvasBlock {
  return {
    id: "block-1",
    position: 0,
    type: "heading",
    revision: 1,
    status: "active",
    semantic_label: "Atomicity",
    payload: { level: 1, text: "Atomicity" },
    source_refs: [],
    degraded_from: null,
  };
}

function coveredTopic(): TopicStripView {
  return {
    id: "topic-1",
    name: "Databases",
    goal: "Understand transactions",
    current_plan_item_id: "item-1",
    current_item_title: "The anomalies isolation exists to prevent",
    current_item_covered: true,
    covered_item_count: 1,
    plan_item_count: 7,
  };
}

function composer(): HTMLElement {
  return screen.getByRole("textbox", { name: "Ask a question or continue the lesson" });
}

function message(role: "user" | "assistant", content: string): StudyMessage {
  return {
    id: `${role}-1`,
    seq: 1,
    run_id: role === "assistant" ? "run-1" : null,
    role,
    content,
    pinned_block_id: null,
    created_at: "2026-08-20T10:00:00Z",
  };
}

function activeRun(): RunView {
  return { id: "run-1", run_seq: 1, trigger: "message", status: "running", started_at: null };
}

function source(scope: SourceScope = "study"): SourceStatusView {
  return {
    id: "source-1",
    filename: "transaction notes.pdf",
    status: "ready",
    error_code: null,
    page_count: 12,
    scope,
  };
}

function streamState(overrides: Partial<StudyStreamState> = {}): StudyStreamState {
  return {
    id: "study-1",
    title: "Transactions",
    language: "en",
    canvas_version: 0,
    messages: [],
    blocks: [],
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

function panel(state: StudyStreamState, onSendMessage: () => Promise<void> = () => Promise.resolve()) {
  return (
    <ChatPanel
      state={state}
      pinnedBlock={null}
      onClearPinnedBlock={() => undefined}
      onSendMessage={onSendMessage}
      onActionChip={() => Promise.resolve()}
    />
  );
}

function typeAndSend(text: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "Ask a question or continue the lesson" }), {
    target: { value: text },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
}

test("renders fenced code as code", () => {
  render(panel(streamState({ messages: [message("assistant", "Try this:\n\n```sql\nSELECT 1;\n```")] })));

  expect(screen.getByText("SELECT 1;", { selector: "code" })).toBeInTheDocument();
});

test("renders a live compaction event inline after the conversation it summarized", () => {
  const first = message("assistant", "Earlier answer");
  const next = { ...message("user", "Next question"), id: "user-2", seq: 2 };
  render(
    panel(
      streamState({
        messages: [first, next],
        compaction_markers: [{ event_seq: 8, after_message_seq: 1 }],
      }),
    ),
  );

  const transcript = screen.getByRole("region", { name: "Tutor conversation" });
  const text = transcript.textContent ?? "";
  expect(text.indexOf("Earlier answer")).toBeLessThan(text.indexOf("Earlier conversation summarized."));
  expect(text.indexOf("Earlier conversation summarized.")).toBeLessThan(text.indexOf("Next question"));
  expect(screen.getByRole("status")).toHaveTextContent("Earlier conversation summarized.");
  expect(screen.queryByRole("button", { name: "Dismiss notice" })).not.toBeInTheDocument();
});

test("renders a GFM table with table semantics", () => {
  const table = "| Level | Reads |\n| --- | --- |\n| Serializable | stable |";
  render(panel(streamState({ messages: [message("assistant", table)] })));

  expect(screen.getByRole("cell", { name: "Serializable" })).toBeInTheDocument();
});

test("renders a streaming partial with unterminated emphasis as plain text", () => {
  const { container } = render(
    panel(
      streamState({
        active_run: {
          id: "run-1",
          run_seq: 1,
          trigger: "message",
          status: "running",
          started_at: null,
        },
        partial_chat: {
          run_id: "run-1",
          text: "A transaction is **atomic",
          through_offset: 25,
          phase: "responding",
        },
      }),
    ),
  );

  expect(screen.getByText("A transaction is **atomic")).toBeInTheDocument();
  expect(container.querySelector("strong")).toBeNull();
});

test("never loads a remote image from model-authored markdown", () => {
  const { container } = render(
    panel(
      streamState({
        messages: [message("assistant", "See ![beacon](https://example.invalid/track.png) here.")],
      }),
    ),
  );

  expect(screen.queryByRole("img")).toBeNull();
  expect(container.innerHTML).not.toContain("example.invalid");
});

test("never turns model-authored html into elements", () => {
  const { container } = render(
    panel(
      streamState({
        messages: [
          message("assistant", 'Never run <img src=x onerror="alert(1)"> from a deck.<script></script>'),
        ],
      }),
    ),
  );

  expect(screen.queryByRole("img")).toBeNull();
  expect(container.querySelector("script")).toBeNull();
  expect(container).toHaveTextContent("Never run");
});

test("shows where a failed run died inside the failure it reports", () => {
  render(
    panel(
      streamState({
        run_error: {
          run_id: "run-1",
          code: "run_execution_failed",
          message: "The tutor could not finish this turn.",
        },
        tool_activity: [
          {
            run_id: "run-1",
            steps: [
              { event_seq: 1, tool_name: "compose_canvas" },
              { event_seq: 2, tool_name: "mark_coverage" },
            ],
          },
        ],
      }),
    ),
  );

  const alert = screen.getByRole("alert");
  expect(alert).toHaveTextContent("This turn failed");
  expect(alert).toHaveTextContent("Built the canvas");
  expect(alert).toHaveTextContent("Tracking progress");
  expect(screen.getByText("Failed here")).toBeInTheDocument();
});

test("an unstarted study invites a conversation and focuses the composer", () => {
  render(panel(streamState()));

  expect(screen.getByText("Your conversation with the tutor appears here.")).toBeInTheDocument();
  expect(screen.queryByText("Questions about this lesson appear here.")).not.toBeInTheDocument();
  expect(composer()).toHaveFocus();
});

test("a taught canvas with no transcript is not an unstarted conversation", () => {
  render(panel(streamState({ blocks: [taughtBlock()] })));

  expect(screen.getByText("Questions about this lesson appear here.")).toBeInTheDocument();
  expect(screen.queryByText("Your conversation with the tutor appears here.")).not.toBeInTheDocument();
  expect(composer()).not.toHaveFocus();
});

test("a covered lesson with an empty canvas is not an unstarted conversation", () => {
  render(panel(streamState({ topic: coveredTopic() })));

  expect(screen.getByText("Questions about this lesson appear here.")).toBeInTheDocument();
  expect(screen.queryByText("Your conversation with the tutor appears here.")).not.toBeInTheDocument();
  expect(composer()).not.toHaveFocus();
});

test("the invitation goes away as soon as there is a conversation", () => {
  render(panel(streamState({ messages: [message("user", "Teach me locks")] })));

  expect(screen.queryByText("Your conversation with the tutor appears here.")).not.toBeInTheDocument();
  expect(screen.queryByText("Questions about this lesson appear here.")).not.toBeInTheDocument();
});

test("a taught canvas drops its caption once someone has spoken", () => {
  render(
    panel(streamState({ blocks: [taughtBlock()], messages: [message("user", "Why atomicity?")] })),
  );

  expect(screen.queryByText("Questions about this lesson appear here.")).not.toBeInTheDocument();
  expect(screen.queryByText("Your conversation with the tutor appears here.")).not.toBeInTheDocument();
});

function railScroller(): HTMLElement {
  const scroller = screen
    .getByRole("region", { name: "Tutor conversation" })
    .querySelector<HTMLElement>(".overflow-y-auto");
  if (scroller === null) {
    throw new Error("chat rail scroll region missing");
  }
  return scroller;
}

const asked = streamState({ messages: [message("user", "Teach me locks")] });
const answered = streamState({
  messages: [message("user", "Teach me locks"), message("assistant", "A lock is a claim.")],
});

test("a turn that lands while the rail is at its bottom is followed there", () => {
  const { rerender } = render(panel(asked));
  const rail = stubScroller(railScroller(), 600, 900);
  rerender(panel(asked));
  expect(rail.top).toBe(300);

  rail.height = 1400;
  rerender(panel(answered));

  expect(rail.top).toBe(800);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("a learner who has scrolled up is not yanked, and is offered the trip back", () => {
  const { rerender } = render(panel(asked));
  const rail = stubScroller(railScroller(), 600, 900);
  rerender(panel(asked));

  rail.top = 0;
  fireEvent.scroll(railScroller());
  rail.height = 1400;
  rerender(panel(answered));

  expect(rail.top).toBe(0);
  fireEvent.click(screen.getByRole("button", { name: "Jump to latest" }));

  expect(rail.top).toBe(800);
  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("the trip back is only offered while there is something below to reach", () => {
  const { rerender } = render(panel(asked));
  stubScroller(railScroller(), 600, 900);
  rerender(panel(asked));

  expect(screen.queryByRole("button", { name: "Jump to latest" })).not.toBeInTheDocument();
});

test("the transcript scroll region is in the tab order", () => {
  render(panel(answered));

  const scroller = railScroller();
  expect(scroller.querySelector("button, a, textarea, [tabindex]")).toBeNull();
  expect(scroller).toHaveAttribute("tabindex", "0");

  scroller.focus();
  expect(scroller).toHaveFocus();
});

test("a running turn can be stopped, and the stop reaches the run's cancel endpoint", async () => {
  let cancelledRunId: string | null = null;
  server.use(
    http.post("/runs/:runId/cancel", ({ params }) => {
      cancelledRunId = String(params.runId);
      return HttpResponse.json({ run_id: cancelledRunId, status: "cancel_requested" });
    }),
  );
  render(panel(streamState({ active_run: activeRun() })));

  fireEvent.click(screen.getByRole("button", { name: "Stop the tutor" }));

  await waitFor(() => expect(cancelledRunId).toBe("run-1"));
});

test("the stop control exists only while a turn is running", () => {
  render(panel(streamState()));

  expect(screen.queryByRole("button", { name: "Stop the tutor" })).not.toBeInTheDocument();
});

test("a running turn locks the composer instead of queuing another message", () => {
  const onSendMessage = vi.fn(() => Promise.resolve());
  render(panel(streamState({ active_run: activeRun() }), onSendMessage));

  const textarea = screen.getByRole("textbox", { name: "Wait for the tutor to finish this turn" });
  expect(textarea).toBeDisabled();
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();

  fireEvent.keyDown(textarea, { key: "Enter" });
  fireEvent.submit(textarea.closest("form")!);

  expect(onSendMessage).not.toHaveBeenCalled();
});

test("Study attachment accepts multiple files and can be used again", async () => {
  let attachmentCount = 0;
  let releaseFirst: (() => void) | undefined;
  const firstFinished = new Promise<void>((resolve) => {
    releaseFirst = resolve;
  });
  server.use(
    http.post("/studies/:studyId/sources", async () => {
      attachmentCount += 1;
      if (attachmentCount === 1) {
        await firstFinished;
      }
      return HttpResponse.json({
        source_id: `source-${attachmentCount}`,
        study_id: "study-1",
        filename: "source.pdf",
        status: "uploaded",
        scope: "study",
      });
    }),
  );
  render(panel(streamState()));
  const input = screen.getByLabelText("Attach a slide deck or PDF");
  const first = new File(["one"], "one.pdf", { type: "application/pdf" });
  const second = new File(["two"], "two.pptx", {
    type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  });

  fireEvent.change(input, { target: { files: [first, second] } });
  await waitFor(() => expect(attachmentCount).toBe(1));
  releaseFirst?.();
  await waitFor(() => expect(attachmentCount).toBe(2));

  const third = new File(["three"], "three.pdf", { type: "application/pdf" });
  fireEvent.change(input, { target: { files: [third] } });
  await waitFor(() => expect(attachmentCount).toBe(3));
});

test("a source removal stays inline, can be cancelled, and is keyboard reachable", () => {
  render(panel(streamState({ sources: [source()] })));

  expect(screen.getByText("transaction notes.pdf · 12 pages")).toBeInTheDocument();
  const remove = screen.getByRole("button", { name: "Remove transaction notes.pdf · 12 pages" });
  expect(remove).toHaveClass("opacity-0");
  remove.focus();
  expect(remove).toHaveFocus();
  fireEvent.click(remove);

  expect(screen.getByText(/Remove transaction notes\.pdf from this study\?/)).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cancel removal of transaction notes.pdf" }));
  expect(screen.queryByText(/Existing canvas content stays/)).not.toBeInTheDocument();
});

test.each([
  ["uploaded", "Preparing transaction notes.pdf…"],
  ["parsing", "Preparing transaction notes.pdf…"],
  ["failed", "transaction notes.pdf could not be read"],
] as const)("keeps the %s source status understandable", (status, label) => {
  render(panel(streamState({ sources: [{ ...source(), status }] })));

  expect(screen.getByText(label)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: `Remove ${label}` })).toBeInTheDocument();
});

test("a ready source without a page count shows only its filename", () => {
  render(panel(streamState({ sources: [{ ...source(), page_count: null }] })));

  expect(screen.getByText("transaction notes.pdf")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Remove transaction notes.pdf" })).toBeInTheDocument();
});

test("a Topic source explains the future-lesson consequence before deletion", async () => {
  let removed: { studyId: string; sourceId: string } | null = null;
  server.use(
    http.delete("/studies/:studyId/sources/:sourceId", ({ params }) => {
      removed = { studyId: String(params.studyId), sourceId: String(params.sourceId) };
      return HttpResponse.json({ id: params.sourceId, deleted: true, scope: "topic" });
    }),
  );
  render(panel(streamState({ sources: [source("topic")] })));

  fireEvent.click(
    screen.getByRole("button", { name: "Remove transaction notes.pdf · 12 pages" }),
  );
  expect(screen.getByText(/Future lessons in this topic will stop using it/)).toBeInTheDocument();
  expect(screen.getByText(/accepted plan and existing canvas stay unchanged/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Confirm removal of transaction notes.pdf" }));

  await waitFor(() =>
    expect(removed).toEqual({ studyId: "study-1", sourceId: "source-1" }),
  );
});

test("a failed source deletion reports the error inside the chip", async () => {
  server.use(
    http.delete("/studies/:studyId/sources/:sourceId", () =>
      HttpResponse.json({ message: "unavailable" }, { status: 503 }),
    ),
  );
  render(panel(streamState({ sources: [source()] })));

  fireEvent.click(
    screen.getByRole("button", { name: "Remove transaction notes.pdf · 12 pages" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Confirm removal of transaction notes.pdf" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not remove transaction notes.pdf. Try again.",
  );
});

test("a stop that fails says so instead of leaving the turn looking stopped", async () => {
  server.use(
    http.post("/runs/:runId/cancel", () =>
      HttpResponse.json({ message: "run already finished" }, { status: 500 }),
    ),
  );
  render(panel(streamState({ active_run: activeRun() })));

  fireEvent.click(screen.getByRole("button", { name: "Stop the tutor" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The tutor could not be stopped. Try again.",
  );
});

test("a send that failed on the way is offered the retry that can work", async () => {
  render(panel(streamState(), () => Promise.reject(new HttpError("upstream unavailable", 503))));

  typeAndSend("does this still work?");

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Your message could not be sent. Try again.",
  );
});

test("a send the server refused is not told to send the same thing again", async () => {
  render(panel(streamState(), () => Promise.reject(new HttpError("Invalid request", 422))));

  typeAndSend("does this still work?");

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Your message could not be sent. Try rewriting it.",
  );
});
