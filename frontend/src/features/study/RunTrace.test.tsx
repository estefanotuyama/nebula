import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import type { RunError, RunPhase, ToolActivityStep } from "@/features/study/types";

import { RunTrace } from "./RunTrace";

const compose: ToolActivityStep = {
  event_seq: 1,
  tool_name: "compose_canvas",
};

const coverage: ToolActivityStep = {
  event_seq: 2,
  tool_name: "mark_coverage",
};

const source: ToolActivityStep = {
  event_seq: 3,
  tool_name: "read_source_pages",
};

const failure: RunError = {
  run_id: "run-1",
  code: "run_execution_failed",
  message: "The tutor could not finish this turn.",
};

function trace(props: {
  steps?: ToolActivityStep[];
  phase?: RunPhase | null;
  failure?: RunError | null;
  startedMs?: number | null;
  endedMs?: number | null;
}) {
  return (
    <RunTrace
      endedMs={props.endedMs ?? null}
      failure={props.failure ?? null}
      phase={props.phase ?? null}
      startedMs={props.startedMs ?? null}
      steps={props.steps ?? []}
    />
  );
}

test("uses contextual active and completed copy for a single tool call", () => {
  const view = render(trace({ steps: [compose], phase: "tool" }));

  expect(screen.getByText("Building the canvas")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();

  view.rerender(trace({ steps: [compose], phase: null }));
  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
});

test("reports memory work inline as run activity", () => {
  const view = render(
    trace({ steps: [{ event_seq: 1, tool_name: "remember_note" }], phase: "tool" }),
  );

  expect(screen.getByText("Noting what helps you")).toBeInTheDocument();
  expect(screen.queryByText(/Memory (?:created|updated):/)).not.toBeInTheDocument();

  view.rerender(trace({ steps: [{ event_seq: 1, tool_name: "remember_note" }], phase: null }));
  expect(screen.getByText("Noted what helps you")).toBeInTheDocument();
});

test("a completed multi-step run names what happened instead of counting steps", () => {
  render(trace({ steps: [compose, coverage], phase: null, startedMs: 0, endedMs: 24_700 }));

  const header = screen.getByRole("button", { name: "Tracked progress, 2 steps, completed" });
  expect(header).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByText("Tracked progress")).toBeInTheDocument();
  expect(screen.getByText("2 steps")).toBeInTheDocument();
  expect(screen.getByText("24.7s")).toBeInTheDocument();
  expect(screen.queryByRole("list")).not.toBeInTheDocument();
});

test("falls back to neutral copy for an unmapped tool", () => {
  render(trace({ steps: [{ event_seq: 1, tool_name: "future_tool" }], phase: null }));

  expect(screen.getByText("Completed a step")).toBeInTheDocument();
});

test("preserves a manual disclosure choice across run phase changes", () => {
  const steps = [compose, coverage];
  const view = render(trace({ steps, phase: "tool" }));
  const toggle = screen.getByRole("button", { name: "Tracking progress, in progress" });

  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "false");

  view.rerender(trace({ steps, phase: null }));
  view.rerender(trace({ steps, phase: "tool" }));
  expect(screen.getByRole("button", { name: "Tracking progress, in progress" })).toHaveAttribute(
    "aria-expanded",
    "false",
  );
});

test("carries one header through the pre-output wait and private reasoning alike", () => {
  const view = render(trace({ phase: "awaiting" }));
  expect(screen.getByRole("status")).toHaveTextContent("Thinking");

  view.rerender(trace({ phase: "thinking" }));
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(screen.getByText("Thinking")).toBeInTheDocument();
});

test("a failed run stays expanded and marks the step it died on", () => {
  const { container } = render(
    trace({
      steps: [source, compose, coverage],
      phase: null,
      failure,
      startedMs: 0,
      endedMs: 12_300,
    }),
  );

  const alert = screen.getByRole("alert");
  expect(screen.getByRole("button", { name: /^This turn failed/ })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  // The two steps that finished keep their checks and their completed copy; the third is where the
  // run died, so it stays in its active copy and is named as the failure point.
  expect(screen.getByText("Read your source")).toBeInTheDocument();
  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
  expect(container.querySelectorAll(".lucide-check")).toHaveLength(2);
  expect(screen.getByText("Tracking progress")).toBeInTheDocument();
  expect(screen.getByText("Failed here")).toBeInTheDocument();
  expect(alert).toHaveTextContent("The tutor could not finish this turn.");
  expect(alert).toHaveTextContent("run_execution_failed");
});

test("a restored run's steps render settled, with nothing scheduled to animate them in", () => {
  vi.useFakeTimers();
  try {
    render(trace({ steps: [source, compose, coverage], phase: "tool" }));

    const rows = within(screen.getByRole("list"));
    expect(rows.getByText("Read your source")).toBeVisible();
    expect(rows.getByText("Built the canvas")).toBeVisible();
    expect(rows.getByText("Tracking progress")).toBeVisible();
    // Steps restored from history are already settled: no staggered entrance, so nothing is queued.
    // A per-row entrance would show up here the way Canvas's 20ms settle timer does.
    expect(vi.getTimerCount()).toBe(0);
  } finally {
    vi.useRealTimers();
  }
});

test("keeps every step visible when no animation ever runs", () => {
  const { container } = render(
    trace({ steps: [source, compose, coverage], phase: "tool", startedMs: Date.now() }),
  );

  // Phase 9 / phase 13 rule: resting layout must never depend on an animation frame. jsdom applies
  // no stylesheet and runs no animations, so this asserts the mechanism rather than the pixels: the
  // reference trace's `fade-up ... both` entrance starts at opacity 0, which leaves an unanimated
  // step invisible instead of merely unanimated. Nothing in the trace may start hidden.
  expect(screen.getByRole("list")).toBeVisible();
  expect(container.querySelector('[class*="opacity-0"]')).toBeNull();
  expect(container.querySelector('[style*="opacity"]')).toBeNull();
  expect(screen.getByRole("list").querySelector('[class*="animate"]')).toBeNull();
});

test("renders the elapsed clock in tabular figures", () => {
  const view = render(trace({ steps: [compose], phase: "tool", startedMs: Date.now() - 3_400 }));

  // A clock whose digits change width every tick shifts the whole header line.
  expect(screen.getByText(/^\d+\.\ds$/)).toHaveClass("tabular-nums");

  view.rerender(trace({ steps: [compose], phase: null, startedMs: 0, endedMs: 24_700 }));
  expect(screen.getByText("24.7s")).toHaveClass("tabular-nums");
});

test("the trace toggle's focus ring is at least as visible as the one it replaced", () => {
  // Measured against the surface it sits on, ring-edge-strong came out at ~1.5:1 -- far below the
  // browser default this override displaced. --color-ring is the white accent ring UX.md permits.
  render(trace({ steps: [compose, coverage], phase: null }));

  expect(screen.getByRole("button", { name: /^Tracked progress/ })).toHaveClass(
    "focus-visible:ring-ring",
  );
});
