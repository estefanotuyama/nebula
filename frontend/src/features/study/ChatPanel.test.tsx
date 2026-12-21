import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";
import { stubScroller } from "@/test/scroll";

import { HttpError } from "@/lib/api";
import type { StudyStreamState } from "@/lib/stream/state";

import { ChatPanel } from "./ChatPanel";
import type {
  CanvasBlock,
  RunView,
  SendMessageCommand,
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

function panel(state: StudyStreamState, onSendMessage: (command: SendMessageCommand) => Promise<void> = () => Promise.resolve()) {
  return (
    <ChatPanel
      state={state}
      pinnedBlock={null}
      onClearPinnedBlock={() => undefined}
      onRevealBlock={() => undefined}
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

function openSources() {
  fireEvent.click(screen.getByText(/Sources available \(/));
}

test("attributes attachments only to their historical learner message", () => {
  render(
    panel(
      streamState({
        messages: [
          {
            ...message("user", "Use these"),
            attachments: [
              { id: "source-1", filename: "first.pdf", removed: false },
              { id: "source-2", filename: "second.pdf", removed: true },
            ],
          },
          { ...message("user", "Next question"), id: "user-2", seq: 2 },
        ],
        sources: [source()],
      }),
    ),
  );

  const articles = screen.getAllByRole("article");
  expect(
    within(articles[0]!).getByLabelText("Message attachments"),
  ).toHaveTextContent("first.pdf");
  expect(
    within(articles[0]!).getByText("second.pdf").closest("li"),
  ).toHaveTextContent("Removed");
  expect(
    within(articles[1]!).queryByLabelText("Message attachments"),
  ).not.toBeInTheDocument();
  expect(within(composer().closest("form")!).queryByText("transaction notes.pdf · 12 pages")).not.toBeInTheDocument();
  expect(screen.getByText(/Sources available \(/).closest("details")).not.toHaveAttribute("open");
  openSources();
  expect(
    screen.getByText("transaction notes.pdf · 12 pages"),
  ).toBeInTheDocument();
});

test("a lesson chip blocks duplicate activation, reports failure, and allows a retry", async () => {
  let finish: ((error?: Error) => void) | undefined;
  const attempts: string[] = [];
  const action = () => {
    attempts.push("start");
    return new Promise<void>((resolve, reject) => {
      finish = (error) => error ? reject(error) : resolve();
    });
  };
  render(
    <ChatPanel
      state={streamState({ action_chips: [{ kind: "start_first_lesson", label: "Start first lesson", target_id: "topic-1" }] })}
      pinnedBlock={null}
      onClearPinnedBlock={() => undefined}
      onRevealBlock={() => undefined}
      onSendMessage={() => Promise.resolve()}
      onActionChip={action}
    />,
  );

  const chip = screen.getByRole("button", { name: "Start first lesson" });
  fireEvent.click(chip);
  fireEvent.click(chip);
  expect(attempts).toHaveLength(1);
  expect(chip).toBeDisabled();
  expect(chip).toHaveTextContent("Starting…");

  finish?.(new Error("offline"));
  expect(await screen.findByRole("alert")).toHaveTextContent("The lesson could not be started. Try again.");
  expect(chip).toBeEnabled();

  fireEvent.click(chip);
  expect(attempts).toHaveLength(2);
  finish?.();
  await waitFor(() => expect(chip).toBeEnabled());
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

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

test("an answer without steps streams where it will rest, with its emphasis already set", () => {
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

  expect(container).toHaveTextContent("A transaction is atomic");
  expect(container.querySelector("strong")).toHaveTextContent("atomic");
  expect(screen.queryByText("Responding")).not.toBeInTheDocument();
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

test("a turn that lands while the rail is at its bottom is followed there", async () => {
  const { rerender } = render(panel(asked));
  const rail = stubScroller(railScroller(), 600, 900);
  rerender(panel(asked));
  expect(rail.top).toBe(300);

  rail.height = 1400;
  rerender(panel(answered));

  await waitFor(() => expect(rail.top).toBe(800));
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
  await waitForStopToArm();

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
  expect(screen.queryByRole("button", { name: "Send message" })).not.toBeInTheDocument();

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

test("sending waits for an in-flight upload and clears only accepted draft attachments", async () => {
  let releaseUpload: (() => void) | undefined;
  const uploaded = new Promise<void>((resolve) => {
    releaseUpload = resolve;
  });
  const sent = vi.fn((command: SendMessageCommand) => {
    void command;
    return Promise.resolve();
  });
  server.use(
    http.post("/studies/:studyId/sources", async () => {
      await uploaded;
      return HttpResponse.json({
        source_id: "source-new",
        study_id: "study-1",
        filename: "new.pdf",
        status: "uploaded",
        scope: "study",
      });
    }),
  );
  render(panel(streamState(), sent));
  fireEvent.change(screen.getByLabelText("Attach a slide deck or PDF"), {
    target: {
      files: [new File(["deck"], "new.pdf", { type: "application/pdf" })],
    },
  });
  expect(screen.getByText("Uploading new.pdf…")).toBeInTheDocument();
  typeAndSend("Read this");
  expect(sent).not.toHaveBeenCalled();
  releaseUpload?.();
  await waitFor(() => expect(sent).toHaveBeenCalledTimes(1));
  expect(sent.mock.calls[0]?.[0]).toMatchObject({
    content: "Read this",
    source_ids: ["source-new"],
  });
  await waitFor(() =>
    expect(screen.queryByText("new.pdf")).not.toBeInTheDocument(),
  );
  expect(composer()).toHaveValue("");
});

test("a failed send retains its draft and attachment with a stable retry ID", async () => {
  server.use(
    http.post("/studies/:studyId/sources", () =>
      HttpResponse.json({
        source_id: "source-new",
        study_id: "study-1",
        filename: "new.pdf",
        status: "uploaded",
        scope: "study",
      }),
    ),
  );
  const sent = vi
    .fn(async (command: SendMessageCommand) => {
      void command;
    })
    .mockRejectedValueOnce(new HttpError("temporary", 503))
    .mockResolvedValueOnce(undefined);
  render(panel(streamState(), sent));
  fireEvent.change(screen.getByLabelText("Attach a slide deck or PDF"), {
    target: {
      files: [new File(["deck"], "new.pdf", { type: "application/pdf" })],
    },
  });
  await screen.findByText("new.pdf");
  typeAndSend("Keep this");
  await screen.findByText("Your message could not be sent. Try again.");
  expect(composer()).toHaveValue("Keep this");
  expect(screen.getByText("new.pdf")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  await waitFor(() => expect(sent).toHaveBeenCalledTimes(2));
  expect(sent.mock.calls[0]?.[0]).toEqual(sent.mock.calls[1]?.[0]);
});

test("a failed upload cannot silently turn an attached draft into a plain send", async () => {
  server.use(
    http.post("/studies/:studyId/sources", () =>
      HttpResponse.json({ message: "upload failed" }, { status: 503 }),
    ),
  );
  const sent = vi.fn(async (command: SendMessageCommand) => {
    void command;
  });
  render(panel(streamState(), sent));
  fireEvent.change(screen.getByLabelText("Attach a slide deck or PDF"), {
    target: { files: [new File(["deck"], "broken.pdf", { type: "application/pdf" })] },
  });
  await screen.findByText("broken.pdf could not be uploaded");
  typeAndSend("Please read this");
  expect(await screen.findByText("An attachment could not be uploaded. Remove it and try again.")).toBeInTheDocument();
  expect(composer()).toHaveValue("Please read this");
  expect(sent).not.toHaveBeenCalled();
});

test("a source removal stays inline, can be cancelled, and is keyboard reachable", () => {
  render(panel(streamState({ sources: [source()] })));
  openSources();

  expect(screen.getByText("transaction notes.pdf · 12 pages")).toBeInTheDocument();
  const remove = screen.getByRole("button", { name: "Remove transaction notes.pdf · 12 pages" });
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
  openSources();

  expect(screen.getByText(label)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: `Remove ${label}` })).toBeInTheDocument();
});

test("a ready source without a page count shows only its filename", () => {
  render(panel(streamState({ sources: [{ ...source(), page_count: null }] })));
  openSources();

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
  openSources();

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
  openSources();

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
  await waitForStopToArm();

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

// Stop ignores clicks briefly after it replaces Send, so a double-click cannot cancel the new turn.
function waitForStopToArm(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 400));
}

function sentBubbles(text: string): HTMLElement[] {
  return screen.queryAllByRole("article").filter((article) => article.textContent === text);
}

test("a sent message shows in the transcript before the server confirms it, and the rail follows it", async () => {
  const { rerender } = render(panel(asked, () => new Promise<void>(() => undefined)));
  const rail = stubScroller(railScroller(), 600, 900);
  rerender(panel(asked, () => new Promise<void>(() => undefined)));

  rail.height = 1000;
  typeAndSend("And deadlocks?");

  expect(sentBubbles("And deadlocks?")).toHaveLength(1);
  expect(composer()).toHaveValue("");
  await waitFor(() => expect(rail.top).toBe(400));
});

test("a send that fails takes back its pending message and restores the draft", async () => {
  render(panel(asked, () => Promise.reject(new HttpError("upstream unavailable", 503))));

  typeAndSend("And deadlocks?");

  expect(await screen.findByRole("alert")).toHaveTextContent("Your message could not be sent. Try again.");
  expect(sentBubbles("And deadlocks?")).toHaveLength(0);
  expect(composer()).toHaveValue("And deadlocks?");
});

const confirmed = streamState({
  messages: [...answered.messages, { ...message("user", "And deadlocks?"), id: "user-2", seq: 3 }],
});

test("a confirmation that arrives mid-lift waits for the pending bubble to land, without duplicating it", () => {
  const { rerender } = render(panel(answered));

  typeAndSend("And deadlocks?");
  const [pending] = sentBubbles("And deadlocks?");

  rerender(panel(confirmed));
  expect(sentBubbles("And deadlocks?")).toEqual([pending]);

  fireEvent.animationEnd(pending);
  expect(sentBubbles("And deadlocks?")).toHaveLength(1);
  expect(sentBubbles("And deadlocks?")[0]).not.toBe(pending);
  expect(composer()).toHaveValue("");
});

test("a confirmation that arrives after the lift ended replaces the pending bubble at once", () => {
  const { rerender } = render(panel(answered));

  typeAndSend("And deadlocks?");
  const [pending] = sentBubbles("And deadlocks?");
  fireEvent.animationEnd(pending);

  rerender(panel(confirmed));
  expect(sentBubbles("And deadlocks?")).toHaveLength(1);
  expect(sentBubbles("And deadlocks?")[0]).not.toBe(pending);
});

test("the pending bubble hands over to the confirmed copy even when no lift animation runs", async () => {
  const { rerender } = render(panel(answered));

  typeAndSend("And deadlocks?");
  const [pending] = sentBubbles("And deadlocks?");
  rerender(panel(confirmed));

  await waitFor(() => expect(sentBubbles("And deadlocks?")[0]).not.toBe(pending));
  expect(sentBubbles("And deadlocks?")).toHaveLength(1);
});

test("only the turn that just finished marks its settling, never restored history", () => {
  const tool_activity = [{ run_id: "run-1", steps: [{ event_seq: 1, tool_name: "compose_canvas" }] }];
  const settled = { ...answered, tool_activity };
  const mode = (root: HTMLElement) => root.querySelector(".nebula-mark")?.getAttribute("data-mode");
  const live = render(panel({ ...asked, tool_activity, active_run: activeRun() }));

  live.rerender(panel(settled));
  expect(mode(live.container)).toBe("settle");

  const restored = render(panel(settled));
  expect(mode(restored.container)).toBe("still");
});

test("a sent message quotes the question it answers and leads back to it", () => {
  const quiz = {
    id: "quiz-1",
    position: 0,
    type: "quiz" as const,
    revision: 1,
    status: "active" as const,
    semantic_label: "What does training learn",
    payload: { question: "What does training learn, and what is computed?", quiz_type: "open" },
    source_refs: [],
    degraded_from: null,
  };
  const reveal = vi.fn();
  render(
    <ChatPanel
      state={streamState({
        blocks: [quiz],
        messages: [{ ...message("user", "The weights."), pinned_block_id: "quiz-1" }],
      })}
      pinnedBlock={null}
      onClearPinnedBlock={() => undefined}
      onRevealBlock={reveal}
      onSendMessage={() => Promise.resolve()}
      onActionChip={() => Promise.resolve()}
    />,
  );

  fireEvent.click(
    screen.getByRole("button", {
      name: "Show on canvas: What does training learn, and what is computed?",
    }),
  );
  expect(reveal).toHaveBeenCalledWith("quiz-1");
});

test("the learner can write and send while the tutor reports background work", async () => {
  const send = vi.fn(() => Promise.resolve());
  render(panel(streamState({ active_run: { ...activeRun(), trigger: "work_settled" } }), send));

  typeAndSend("What about long sentences?");

  await waitFor(() => expect(send).toHaveBeenCalled());
  expect(screen.queryByRole("button", { name: /stop/i })).not.toBeInTheDocument();
});
