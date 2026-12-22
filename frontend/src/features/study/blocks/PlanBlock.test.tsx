import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import type { CanvasBlock } from "../types";
import { PlanBlock } from "./PlanBlock";

function plan(version = 1): CanvasBlock {
  return {
    id: "plan-1",
    position: 0,
    type: "plan",
    revision: version,
    status: "active",
    semantic_label: "Plan",
    payload: { plan_id: "p1", version, status: "validated", title: "Statistics", items: [], changes: [] },
    source_refs: [],
    degraded_from: null,
  };
}

test("an accepted plan says so for good and never offers the button again", async () => {
  const view = render(<PlanBlock block={plan()} onAcceptPlan={vi.fn(() => Promise.resolve())} />);

  fireEvent.click(screen.getByRole("button", { name: "Accept plan" }));

  // The Study may take a moment longer to learn that the plan became a Topic.
  expect(await screen.findByText("Accepted")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();

  view.rerender(<PlanBlock block={plan()} />);
  expect(screen.getByText("Accepted")).toBeInTheDocument();

  view.rerender(<PlanBlock block={plan(2)} />);
  expect(screen.queryByText("Accepted")).not.toBeInTheDocument();
});

test("a plan that could not be accepted can be tried again", async () => {
  render(<PlanBlock block={plan()} onAcceptPlan={vi.fn(() => Promise.reject(new Error("offline")))} />);

  fireEvent.click(screen.getByRole("button", { name: "Accept plan" }));

  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Accept plan" })).toBeEnabled();
});
