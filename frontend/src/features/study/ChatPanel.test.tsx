import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";
import { stubScroller } from "@/test/scroll";

import { HttpError } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";

import { ChatPanel } from "./ChatPanel";
import type { CanvasBlock, RunView, StudyMessage, TopicStripView } from "./types";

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

test("renders a fenced code block inside its own scroll box", () => {
  render(panel(streamState({ messages: [message("assistant", "Try this:\n\n```sql\nSELECT 1;\n```")] })));

  const code = screen.getByText("SELECT 1;");
  expect(code.tagName).toBe("CODE");
  expect(code.closest("pre")).toHaveClass("overflow-x-auto");
});

test("renders a GFM table inside its own scroll box", () => {
  const table = "| Level | Reads |\n| --- | --- |\n| Serializable | stable |";
  render(panel(streamState({ messages: [message("assistant", table)] })));

  expect(screen.getByRole("cell", { name: "Serializable" })).toBeInTheDocument();
  expect(screen.getByRole("table").parentElement).toHaveClass("overflow-x-auto");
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

test("renders plain chat prose unchanged and keeps its paragraphs apart", () => {
  render(panel(streamState({ messages: [message("user", "First paragraph.\n\nSecond paragraph.")] })));

  const first = screen.getByText("First paragraph.");
  const second = screen.getByText("Second paragraph.");
  expect(first.tagName).toBe("P");
  expect(first).toHaveClass("whitespace-pre-wrap", "leading-relaxed");
  expect(first.parentElement).toBe(second.parentElement);
  expect(first.parentElement).toHaveClass("space-y-3");
});

test("keeps the conversation column shrinkable so wide content cannot widen the rail", () => {
  render(panel(streamState({ messages: [message("assistant", "```\nlong line of code that is wider than the rail\n```")] })));

  // jsdom does no layout, so this asserts the mechanism rather than the pixels. Verified in a real
  // browser at 1440x900: without min-w-0 the section rendered 665px inside a 504px rail and every
  // message overflowed; with it the section matches the rail and the pre scrolls inside its own box.
  expect(screen.getByRole("region", { name: "Tutor conversation" })).toHaveClass("min-w-0");
});

test("never loads a remote image from model-authored markdown", () => {
  const { container } = render(
    panel(
      streamState({
        messages: [message("assistant", "See ![beacon](https://example.invalid/track.png) here.")],
      }),
    ),
  );

  // The URL must not reach the DOM at all: no <img> to fetch it, and no attribute carrying it.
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

test("keeps wide chat content from widening the rail", () => {
  const token = "supercalifragilistic".repeat(6);
  const line = "x".repeat(200);
  render(panel(streamState({ messages: [message("assistant", `${token}\n\n\`\`\`\n${line}\n\`\`\``)] })));

  expect(screen.getByText(token).parentElement).toHaveClass("wrap-anywhere");
  expect(screen.getByText(line).closest("pre")).toHaveClass("overflow-x-auto");
  expect(screen.getByRole("region", { name: "Tutor conversation" }).className).not.toMatch(
    /overflow-x/,
  );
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

  // Phase 15 exists because a failed run looked identical to a hung one: the error and the trace
  // that shows where it died are one thing, not two unconnected panels.
  const alert = screen.getByRole("alert");
  expect(alert).toHaveTextContent("This turn failed");
  expect(alert).toHaveTextContent("Built the canvas");
  expect(alert).toHaveTextContent("Tracking progress");
  expect(screen.getByText("Failed here")).toBeInTheDocument();
});

test("an unstarted study invites a conversation and focuses the composer", () => {
  // The empty canvas + empty chat is the one case that is still an unstarted conversation.
  render(panel(streamState()));

  expect(screen.getByText("Your conversation with the tutor appears here.")).toBeInTheDocument();
  expect(screen.queryByText("Questions about this lesson appear here.")).not.toBeInTheDocument();
  expect(composer()).toHaveFocus();
});

test("a taught canvas with no transcript is not an unstarted conversation", () => {
  // Seeded Atomicity / B-trees restore this way: full canvas, messages.length === 0. The rail
  // that says the conversation has not begun, with the caret already in the composer, is the
  // orientation of a study nobody has taught.
  render(panel(streamState({ blocks: [taughtBlock()] })));

  expect(screen.getByText("Questions about this lesson appear here.")).toBeInTheDocument();
  expect(screen.queryByText("Your conversation with the tutor appears here.")).not.toBeInTheDocument();
  expect(composer()).not.toHaveFocus();
});

test("a covered lesson with an empty canvas is not an unstarted conversation", () => {
  // The canvas already names the contradiction (§7.4). Keying the rail off blocks.length alone
  // put covered-empty in the unstarted bucket: invitation copy plus autofocus.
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

// max-w caps a bubble but cannot shrink one: a block-level article at ml-auto max-w-[85%] drew a
// 394px slab around 35px of ink for "hello".
test("a short message's bubble hugs its text", () => {
  render(panel(streamState({ messages: [message("user", "hello")] })));

  const bubble = screen.getByText("hello").closest("article");
  expect(bubble).toHaveClass("w-fit", "ml-auto", "max-w-[85%]");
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

// The pane measures zero until the stub lands, so every one of these re-renders once with the
// geometry in place: that render is the resting state a browser already has on its first paint.
//
// Measured in a browser at 1280x800 before the fix, with the rail pinned at its exact maximum
// scroll: one turn took the rail's scrollHeight 673 -> 823 while scrollTop stayed at 30.5, so 150px
// of the new turn sat below the fold and the only pixels that changed were the composer emptying.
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

// Overflow without a tab stop is pointer-only. A settled one-step turn has no RunTrace button, and
// the composer is a sibling of this region, not a descendant. jsdom does not move scrollTop on
// Arrow/Page keys, so this asserts the mechanism: the existing scroller is in the tab order.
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
