import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { TopicStrip } from "./TopicStrip";
import type { TopicDashboard, TopicPlanItem, TopicStripView } from "./types";

const topic: TopicStripView = {
  id: "topic-1",
  name: "Concurrency control",
  goal: "Understand isolation",
  current_plan_item_id: "item-1",
  current_item_title: "What a transaction promises",
  current_item_covered: true,
  covered_item_count: 1,
  plan_item_count: 3,
};

function item(overrides: Partial<TopicPlanItem>): TopicPlanItem {
  return {
    id: "item-1",
    item_key: "k1",
    title: "What a transaction promises",
    objective: "Name the four guarantees",
    prerequisites: [],
    page_ranges: [],
    state: "covered",
    study_id: "study-1",
    has_canvas: true,
    ...overrides,
  };
}

const dashboard: TopicDashboard = {
  id: "topic-1",
  name: "Concurrency control",
  goal: "Understand isolation",
  next_plan_item_id: "item-2",
  studies: [],
  accepted_plan: {
    id: "plan-1",
    version: 1,
    title: "Concurrency control",
    overview: "From transactions to serializable",
    items: [
      item({}),
      item({ id: "item-2", item_key: "k2", title: "Snapshot isolation", state: "not_started", study_id: null, has_canvas: false }),
      item({ id: "item-3", item_key: "k3", title: "Write skew", state: "not_started", study_id: null, has_canvas: false }),
    ],
  },
};

function renderFlyout() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <TopicStrip onClose={() => undefined} open topic={topic} />
    </QueryClientProvider>,
  );
}

test("an unstarted plan item is a live control that starts its lesson", async () => {
  let body: unknown = null;
  server.use(
    http.get("/topics/topic-1", () => HttpResponse.json(dashboard)),
    http.post("/topics/topic-1/lessons", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        kind: "lesson_launch",
        topic_id: "topic-1",
        study_id: "study-9",
        plan_item_id: "item-2",
        run_id: "run-1",
        route: "/studies/study-9",
      });
    }),
  );
  renderFlyout();

  const row = await screen.findByRole("button", { name: /Start lesson.*Snapshot isolation/ });
  expect(row).toBeEnabled();

  fireEvent.click(row);

  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
  expect(body).toMatchObject({ plan_item_id: "item-2" });
});

test("every plan row is reachable from the keyboard", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard)));
  renderFlyout();

  await screen.findByRole("button", { name: /Open study.*What a transaction promises/ });
  const rows = screen.getAllByRole("listitem").map((row) => row.querySelector("button"));

  expect(rows).toHaveLength(3);
  expect(rows.every((row) => row !== null && !row.disabled)).toBe(true);
});

test("a lesson that could not be started says so in the flyout", async () => {
  server.use(
    http.get("/topics/topic-1", () => HttpResponse.json(dashboard)),
    http.post("/topics/topic-1/lessons", () =>
      HttpResponse.json({ message: "nope" }, { status: 500 }),
    ),
  );
  renderFlyout();

  fireEvent.click(await screen.findByRole("button", { name: /Start lesson.*Write skew/ }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The lesson could not be started. Try again.",
  );
});

test("an assigned lesson without canvas starts a lesson instead of opening its empty study", async () => {
  let startedFor: unknown;
  const assigned = {
    ...dashboard,
    accepted_plan: {
      ...dashboard.accepted_plan!,
      items: dashboard.accepted_plan!.items.map((planItem) =>
        planItem.id === "item-2" ? { ...planItem, state: "in_progress" as const, study_id: "study-empty" } : planItem,
      ),
    },
  };
  server.use(
    http.get("/topics/topic-1", () => HttpResponse.json(assigned)),
    http.post("/topics/topic-1/lessons", async ({ request }) => {
      startedFor = await request.json();
      return HttpResponse.json({ kind: "lesson_launch", topic_id: "topic-1", study_id: "study-9", plan_item_id: "item-2", run_id: "run-1", route: "/studies/study-9" });
    }),
  );
  renderFlyout();

  fireEvent.click(await screen.findByRole("button", { name: /Start lesson.*Snapshot isolation/ }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
  expect(startedFor).toMatchObject({ plan_item_id: "item-2" });
});

test("a failed flyout load can be retried without closing it", async () => {
  let requests = 0;
  server.use(http.get("/topics/topic-1", () => {
    requests += 1;
    return requests === 1
      ? HttpResponse.json({ message: "offline" }, { status: 400 })
      : HttpResponse.json(dashboard);
  }));
  renderFlyout();

  expect(await screen.findByText("The plan could not be loaded.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry loading plan" }));
  expect(await screen.findByRole("button", { name: /Start lesson.*Snapshot isolation/ })).toBeInTheDocument();
  expect(requests).toBe(2);
});

test("the flyout marks where the learner is standing and never calls it next", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard)));
  renderFlyout();

  const here = await screen.findByText("You’re here");
  expect(here.closest("li")).toHaveTextContent("What a transaction promises");
  expect(screen.queryByText("Next")).not.toBeInTheDocument();
});

test("a plan row says its state and where the learner is, to a screen reader too", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard)));
  renderFlyout();

  const current = await screen.findByRole("button", { name: /What a transaction promises/ });
  expect(current.getAttribute("aria-label")).toBeNull();
  expect(current.textContent).toContain("You’re here");
  expect(current).toHaveAccessibleName(/Covered/);
  expect(current).toHaveAccessibleName(/You’re here/);

  const other = screen.getByRole("button", { name: /Snapshot isolation/ });
  expect(other).toHaveAccessibleName(/Not started/);
  expect(other).toHaveAccessibleName(/Start lesson/);
});

test("closing the flyout removes the dialog", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard)));
  const client = new QueryClient();
  const flyout = (open: boolean) => (
    <QueryClientProvider client={client}>
      <TopicStrip onClose={() => undefined} open={open} topic={topic} />
    </QueryClientProvider>
  );
  const { rerender } = render(flyout(true));
  expect(screen.getByRole("dialog", { name: "Topic plan" })).toBeInTheDocument();

  rerender(flyout(false));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});

test("a closing flyout stops taking clicks and acting as a modal before its exit ends", () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard)));
  const client = new QueryClient();
  const flyout = (open: boolean) => (
    <QueryClientProvider client={client}>
      <TopicStrip onClose={() => undefined} open={open} topic={topic} />
    </QueryClientProvider>
  );
  const { rerender } = render(flyout(true));
  const dialog = screen.getByRole("dialog", { name: "Topic plan" });
  expect(dialog.closest("[inert]")).toBeNull();

  rerender(flyout(false));
  expect(dialog).toBeInTheDocument();
  expect(dialog.closest("[inert]")).not.toBeNull();
});
