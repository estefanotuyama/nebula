import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import type { ToolActivityStep } from "@/features/study/types";

import {
  AwaitingIndicator,
  ThinkingIndicator,
  ToolActivityTrace,
} from "./ToolActivityTrace";

const compose: ToolActivityStep = {
  event_seq: 1,
  tool_name: "compose_canvas",
};

test("uses contextual active and completed copy for a single tool call", () => {
  const view = render(<ToolActivityTrace steps={[compose]} active />);

  expect(screen.getByText("Building the canvas")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();

  view.rerender(<ToolActivityTrace steps={[compose]} active={false} />);
  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
});

test("groups multiple calls under a generic expandable header", () => {
  const steps: ToolActivityStep[] = [
    compose,
    { event_seq: 2, tool_name: "mark_coverage" },
  ];
  const view = render(<ToolActivityTrace steps={steps} active />);

  expect(screen.getByRole("button", { name: "2 steps in progress" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  expect(screen.getByText("Built the canvas")).toBeInTheDocument();
  expect(screen.getByText("Tracking progress")).toBeInTheDocument();

  view.rerender(<ToolActivityTrace steps={steps} active={false} />);
  expect(screen.getByRole("button", { name: "2 steps completed" })).toHaveAttribute(
    "aria-expanded",
    "false",
  );
  expect(screen.queryByRole("list")).not.toBeInTheDocument();
});

test("falls back to neutral copy for an unmapped tool", () => {
  render(
    <ToolActivityTrace
      steps={[{ event_seq: 1, tool_name: "future_tool" }]}
      active={false}
    />,
  );

  expect(screen.getByText("Completed a step")).toBeInTheDocument();
});

test("preserves a manual disclosure choice across active phase changes", () => {
  const steps: ToolActivityStep[] = [
    compose,
    { event_seq: 2, tool_name: "mark_coverage" },
  ];
  const view = render(<ToolActivityTrace steps={steps} active />);
  const toggle = screen.getByRole("button", { name: "2 steps in progress" });

  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "false");

  view.rerender(<ToolActivityTrace steps={steps} active={false} />);
  view.rerender(<ToolActivityTrace steps={steps} active />);
  expect(screen.getByRole("button", { name: "2 steps in progress" })).toHaveAttribute(
    "aria-expanded",
    "false",
  );
});

test("renders distinct private-thinking and initial-awaiting indicators", () => {
  const view = render(<ThinkingIndicator />);
  expect(screen.getByText("Thinking")).toBeInTheDocument();

  view.rerender(<AwaitingIndicator />);
  expect(screen.getByRole("status", { name: "Waiting for tutor" })).toBeInTheDocument();
  expect(screen.queryByText("Thinking")).not.toBeInTheDocument();
});
