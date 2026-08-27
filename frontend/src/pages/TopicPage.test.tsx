import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import type { TopicDashboard } from "@/features/study/types";
import { server } from "@/test/server";

import { TopicPage } from "./TopicPage";

function dashboard(overrides: Partial<TopicDashboard> = {}): TopicDashboard {
  return {
    id: "topic-1",
    name: "Databases",
    goal: "Understand transactions",
    accepted_plan: {
      id: "plan-1",
      version: 1,
      title: "Transaction foundations",
      overview: "Build foundations before applying them.",
      items: [
        {
          id: "item-1",
          item_key: "foundation",
          title: "Foundation",
          objective: "Explain transaction boundaries.",
          prerequisites: [],
          page_ranges: [],
          state: "covered",
          study_id: "study-1",
          has_canvas: true,
        },
        {
          id: "item-2",
          item_key: "application",
          title: "Application",
          objective: "Apply transaction boundaries safely.",
          prerequisites: ["foundation"],
          page_ranges: [],
          state: "not_started",
          study_id: null,
          has_canvas: false,
        },
      ],
    },
    next_plan_item_id: "item-2",
    studies: [],
    ...overrides,
  };
}

function lessonLaunch() {
  return {
    kind: "lesson_launch",
    topic_id: "topic-1",
    study_id: "study-9",
    plan_item_id: "item-2",
    run_id: "run-9",
    route: "/studies/study-9",
  };
}

function renderTopic() {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <TopicPage topicId="topic-1" />
    </QueryClientProvider>,
  );
}

test("shows progress math and the continue button, and routes rows by started state", async () => {
  server.use(
    http.get("/topics/topic-1", () => HttpResponse.json(dashboard())),
    http.post("/topics/topic-1/lessons", () => HttpResponse.json(lessonLaunch())),
  );
  renderTopic();

  expect(await screen.findByText("1 of 2 covered")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Continue: Application" })).toBeInTheDocument();
  // Same face, same size, one optical treatment: see App.test.tsx.
  expect(screen.getByRole("heading", { name: "Databases" })).toHaveClass("serif", "tracking-tight");

  fireEvent.click(screen.getByRole("button", { name: /Open study.*Foundation/ }));
  expect(window.location.pathname).toBe("/studies/study-1");
});

test("an unstarted plan row starts a lesson", async () => {
  server.use(
    http.get("/topics/topic-1", () => HttpResponse.json(dashboard())),
    http.post("/topics/topic-1/lessons", () => HttpResponse.json(lessonLaunch())),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: /Start lesson.*Application/ }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
});

test("continue starts a lesson when the next item's study has no canvas", async () => {
  const plan = dashboard().accepted_plan;
  if (plan === null) {
    throw new Error("expected a plan");
  }
  let startedFor: unknown;
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json(
        dashboard({
          accepted_plan: {
            ...plan,
            items: [
              plan.items[0],
              {
                ...plan.items[1],
                state: "in_progress",
                study_id: "study-empty",
                has_canvas: false,
              },
            ],
          },
        }),
      ),
    ),
    http.post("/topics/topic-1/lessons", async ({ request }) => {
      startedFor = await request.json();
      return HttpResponse.json(lessonLaunch());
    }),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: "Continue: Application" }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
  expect(startedFor).toMatchObject({ plan_item_id: "item-2" });
});

test("a plan row with an assigned study and no canvas starts a lesson", async () => {
  const plan = dashboard().accepted_plan;
  if (plan === null) {
    throw new Error("expected a plan");
  }
  let startedFor: unknown;
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json(
        dashboard({
          accepted_plan: {
            ...plan,
            items: [
              plan.items[0],
              {
                ...plan.items[1],
                state: "in_progress",
                study_id: "study-empty",
                has_canvas: false,
              },
            ],
          },
        }),
      ),
    ),
    http.post("/topics/topic-1/lessons", async ({ request }) => {
      startedFor = await request.json();
      return HttpResponse.json(lessonLaunch());
    }),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: /Open study.*Application/ }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
  expect(startedFor).toMatchObject({ plan_item_id: "item-2" });
});

test("continue opens the existing study when it already has a canvas", async () => {
  const plan = dashboard().accepted_plan;
  if (plan === null) {
    throw new Error("expected a plan");
  }
  let started = false;
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json(
        dashboard({
          next_plan_item_id: "item-1",
          accepted_plan: {
            ...plan,
            items: [
              { ...plan.items[0], state: "in_progress", has_canvas: true },
              plan.items[1],
            ],
          },
        }),
      ),
    ),
    http.post("/topics/topic-1/lessons", () => {
      started = true;
      return HttpResponse.json(lessonLaunch());
    }),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: "Continue: Foundation" }));
  expect(window.location.pathname).toBe("/studies/study-1");
  expect(started).toBe(false);
});

test("a covered plan row opens its study without starting a lesson, even when the canvas is empty", async () => {
  const plan = dashboard().accepted_plan;
  if (plan === null) {
    throw new Error("expected a plan");
  }
  let started = false;
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json(
        dashboard({
          accepted_plan: {
            ...plan,
            items: [{ ...plan.items[0], has_canvas: false }, plan.items[1]],
          },
        }),
      ),
    ),
    http.post("/topics/topic-1/lessons", () => {
      started = true;
      return HttpResponse.json(lessonLaunch());
    }),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: /Open study.*Foundation/ }));
  expect(window.location.pathname).toBe("/studies/study-1");
  expect(started).toBe(false);
});

test("shows the empty-plan invitation and no continue button when there is no plan", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard({ accepted_plan: null, next_plan_item_id: null }))));
  renderTopic();

  expect(await screen.findByText("No plan yet")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Start a study" })).toBeInTheDocument();
  expect(screen.queryByText(/covered/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Continue:/ })).not.toBeInTheDocument();
});

test("omits the continue button when the plan has no next item", async () => {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard({ next_plan_item_id: null }))));
  renderTopic();

  expect(await screen.findByText("1 of 2 covered")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Continue:/ })).not.toBeInTheDocument();
});

test("keeps Continue on the title row instead of wrapping it under the heading", async () => {
  const plan = dashboard().accepted_plan;
  if (plan === null) {
    throw new Error("expected a plan");
  }
  server.use(
    http.get("/topics/topic-1", () =>
      HttpResponse.json(
        dashboard({
          name: "Concurrency control, end to end",
          goal: "Understand concurrency control well enough to choose an isolation level and defend it.",
          accepted_plan: {
            ...plan,
            items: [
              plan.items[0],
              { ...plan.items[1], title: "Isolation levels as a trade, not a ladder" },
            ],
          },
        }),
      ),
    ),
  );
  renderTopic();

  const heading = await screen.findByRole("heading", { name: "Concurrency control, end to end" });
  const header = heading.closest("header");
  expect(header).not.toBeNull();
  // jsdom does no layout, so this asserts the mechanism rather than the pixels. Verified at
  // 1440×900 and 1280×800 on the review fixture: flex-wrap dropped Continue under the h1
  // (Continue y=136 vs h1 y=40) when the title column's max-content plus the 28ch primary
  // overflowed max-w-5xl by a few dozen pixels. nowrap + min-w-0 lets the h1 wrap in the
  // leftover width instead of reflowing the view's one primary onto a second row.
  expect(header).toHaveClass("flex-nowrap");
  expect(header).not.toHaveClass("flex-wrap");
  expect(heading.parentElement).toHaveClass("min-w-0", "flex-1");
  expect(screen.getByRole("button", { name: /Continue:/ }).parentElement).toHaveClass("shrink-0");
});
