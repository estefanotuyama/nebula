import { render, screen, waitFor } from "@testing-library/react";
import { MotionGlobalConfig } from "framer-motion";

import type { StudyStreamState } from "@/lib/stream/state";

import { StudyShell } from "./StudyShell";
import { StudyContext, type StudyContextValue } from "./studyContext";
import type { CanvasBlock } from "./types";

MotionGlobalConfig.skipAnimations = true;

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

function streamState(blocks: CanvasBlock[]): StudyStreamState {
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
    pending_jobs: [],
    action_chips: [],
    topic: null,
    sources: [],
    cursor: 0,
  };
}

function shell(state: StudyStreamState, compactionNotice: string | null = null) {
  const value: StudyContextValue = {
    state,
    resyncError: null,
    pinnedBlock: null,
    memoryUndo: null,
    compactionNotice,
    dismissCompactionNotice: () => undefined,
    pinBlock: () => undefined,
    clearPinnedBlock: () => undefined,
    sendMessage: () => Promise.resolve(),
    submitInteraction: () => Promise.resolve(),
    acceptPlan: () => Promise.reject(new Error("unused in layout tests")),
    undoMemory: () => Promise.resolve(),
  };
  return (
    <StudyContext.Provider value={value}>
      <StudyShell />
    </StudyContext.Provider>
  );
}

function chatRail(): HTMLElement {
  const rail = screen.getByRole("region", { name: "Tutor conversation" }).parentElement;
  if (!(rail instanceof HTMLElement)) {
    throw new Error("chat rail wrapper missing");
  }
  return rail;
}

// Regression: Motion cannot interpolate minmax()/fr templates, so the live
// chat_only->split transition must land on a plain percentage rail width.
test("live chat_only to split transition lands the chat rail at its resting width", async () => {
  window.localStorage.setItem("nebula.study.rail-width", "40");
  try {
    const { rerender } = render(shell(streamState([])));
    expect(screen.getByRole("main", { name: "Study" })).toHaveAttribute("data-phase", "chat_only");

    rerender(shell(streamState([textBlock()])));

    expect(screen.getByRole("main", { name: "Study" })).toHaveAttribute("data-phase", "split");
    await waitFor(() => {
      expect(chatRail().style.width).toBe("40%");
    });
    expect(screen.getByRole("region", { name: "Lesson canvas" })).toBeInTheDocument();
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

test("renders the compaction notice when the study has been condensed", () => {
  render(shell(streamState([textBlock()]), "Condensed the earlier conversation. The full transcript is untouched."));
  expect(
    screen.getByText("Condensed the earlier conversation. The full transcript is untouched."),
  ).toBeInTheDocument();
});

test("study opened with blocks rests at the persisted rail width", async () => {
  window.localStorage.setItem("nebula.study.rail-width", "25");
  try {
    render(shell(streamState([textBlock()])));

    expect(screen.getByRole("main", { name: "Study" })).toHaveAttribute("data-phase", "split");
    await waitFor(() => {
      expect(chatRail().style.width).toBe("25%");
    });
  } finally {
    window.localStorage.removeItem("nebula.study.rail-width");
  }
});
