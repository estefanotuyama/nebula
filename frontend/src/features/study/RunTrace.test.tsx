import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";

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
}) {
  return (
    <RunTrace
      failure={props.failure ?? null}
      phase={props.phase ?? null}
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

  expect(screen.getByText("Saving a memory")).toBeInTheDocument();
  expect(screen.queryByText(/Memory (?:created|updated):/)).not.toBeInTheDocument();

  view.rerender(trace({ steps: [{ event_seq: 1, tool_name: "remember_note" }], phase: null }));
  expect(screen.getByText("Saved a memory")).toBeInTheDocument();
});

test("a completed multi-step run names what happened instead of counting steps", () => {
  render(trace({ steps: [compose, coverage], phase: null }));

  const header = screen.getByRole("button", { name: "Tracked progress, 2 steps, completed" });
  expect(header).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByText("Tracked progress")).toBeInTheDocument();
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
  expect(toggle).toHaveAttribute("aria-expanded", "true");

  view.rerender(trace({ steps, phase: null }));
  view.rerender(trace({ steps, phase: "tool" }));
  expect(screen.getByRole("button", { name: "Tracking progress, in progress" })).toHaveAttribute(
    "aria-expanded",
    "true",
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
  render(
    trace({
      steps: [source, compose, coverage],
      phase: null,
      failure,
    }),
  );

  const alert = screen.getByRole("alert");
  expect(screen.getByRole("button", { name: /^This turn failed/ })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  expect(screen.getByText("Read your source")).toBeInTheDocument();
  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
  expect(screen.getByText("Tracking progress")).toBeInTheDocument();
  expect(screen.getByText("Failed here")).toBeInTheDocument();
  expect(alert).toHaveTextContent("The tutor could not finish this turn.");
  expect(alert).toHaveTextContent("run_execution_failed");
});

test("opened steps read at once, without waiting on an animation", () => {
  const { container } = render(trace({ steps: [source, compose, coverage], phase: "tool" }));
  fireEvent.click(screen.getByRole("button"));

  const rows = within(screen.getByRole("list"));
  expect(rows.getByText("Read your source")).toBeVisible();
  expect(rows.getByText("Built the canvas")).toBeVisible();
  expect(rows.getByText("Tracking progress")).toBeVisible();
  // Entrances that start transparent would gate visibility on the animation running.
  expect(container.querySelector('[class*="opacity-0"], [style*="opacity"], .motion-roll-in, .motion-rise')).toBeNull();
});

test("a step that arrives while the list is open enters without waiting behind the stagger", () => {
  const initial = Array.from({ length: 8 }, (_, index) => ({ event_seq: index + 1, tool_name: "compose_canvas" }));
  const view = render(trace({ steps: initial, phase: "tool" }));
  fireEvent.click(screen.getByRole("button"));
  const late = { event_seq: 9, tool_name: "draft_plan" };

  view.rerender(trace({ steps: [...initial, late], phase: "tool" }));

  const row = within(screen.getByRole("list")).getByText("Drafting a plan").closest("li");
  expect(row).toHaveStyle({ animationDelay: "0ms" });
});

test("a live mark assembles once, then its motion follows what the tutor is doing", () => {
  const mode = () => document.querySelector(".nebula-mark")?.getAttribute("data-mode");
  const view = render(trace({ phase: "thinking" }));
  expect(mode()).toBe("assemble");

  fireEvent.animationEnd(document.querySelector(".nebula-mark")!);
  expect(mode()).toBe("thinking");

  view.rerender(trace({ steps: [compose], phase: "tool" }));
  expect(mode()).toBe("composing");

  view.rerender(trace({ steps: [compose, source], phase: "tool" }));
  expect(mode()).toBe("tool");

  view.rerender(trace({ steps: [compose, source], phase: null }));
  expect(mode()).toBe("still");
});

test("a settled mark pulses only for the turn that just finished", () => {
  const mode = () => document.querySelector(".nebula-mark")?.getAttribute("data-mode");
  const view = render(<RunTrace failure={null} justSettled phase={null} steps={[compose]} />);
  expect(mode()).toBe("settle");

  view.rerender(trace({ steps: [compose], phase: null }));
  expect(mode()).toBe("still");
});

test("one line names each step, and is already settled when the answer starts", () => {
  const steps = [source, compose];
  const view = render(trace({ steps, phase: "tool" }));
  expect(screen.getByRole("button")).toHaveTextContent(/^Building the canvas$/);
  expect(screen.queryByRole("list")).not.toBeInTheDocument();

  view.rerender(trace({ steps, phase: "thinking" }));
  expect(screen.getByRole("button")).toHaveTextContent(/^Built the canvas$/);

  view.rerender(trace({ steps, phase: "responding" }));
  expect(screen.getByRole("button")).toHaveTextContent(/^Built the canvas$/);
});
