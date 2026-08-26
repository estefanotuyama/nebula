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
        },
      ],
    },
    next_plan_item_id: "item-2",
    studies: [],
    ...overrides,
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
    http.post("/topics/topic-1/lessons", () =>
      HttpResponse.json({
        kind: "lesson_launch",
        topic_id: "topic-1",
        study_id: "study-9",
        plan_item_id: "item-2",
        run_id: "run-9",
        route: "/studies/study-9",
      }),
    ),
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
    http.post("/topics/topic-1/lessons", () =>
      HttpResponse.json({
        kind: "lesson_launch",
        topic_id: "topic-1",
        study_id: "study-9",
        plan_item_id: "item-2",
        run_id: "run-9",
        route: "/studies/study-9",
      }),
    ),
  );
  renderTopic();

  fireEvent.click(await screen.findByRole("button", { name: /Start lesson.*Application/ }));
  await waitFor(() => expect(window.location.pathname).toBe("/studies/study-9"));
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
