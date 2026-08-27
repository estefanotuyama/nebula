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

// UX.md §6 inherits §5's rows ("has study -> open it; else -> start lesson"), and the topic dashboard
// implements exactly that. The flyout instead rendered the unstarted majority as disabled buttons
// pixel-identical to the live ones -- measured on the seeded plan, 4 of 7 rows carried opacity 1, the
// same rgb(246, 247, 249) title and the same cursor, and left the tab order with nothing saying why.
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

// `current_plan_item_id` is this study's own plan item; the topic dashboard's "Next" tag comes from
// `next_plan_item_id`, the first item not yet covered. For most of a plan's life those are different
// rows, so a flyout borrowing the dashboard's word points a learner scanning for what is left at the
// lesson already open on their screen.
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

  // aria-label on a button replaces everything inside it. The status glyph carries its own label and
  // the tag was just added beside the title, and neither of them reached the accessible name.
  const current = await screen.findByRole("button", { name: /What a transaction promises/ });
  expect(current.getAttribute("aria-label")).toBeNull();
  expect(current.textContent).toContain("You’re here");
  expect(current).toHaveAccessibleName(/Covered/);
  expect(current).toHaveAccessibleName(/You’re here/);

  const other = screen.getByRole("button", { name: /Snapshot isolation/ });
  expect(other).toHaveAccessibleName(/Not started/);
  expect(other).toHaveAccessibleName(/Start lesson/);
});
