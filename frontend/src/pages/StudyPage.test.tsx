import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { delay, http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { StudyPage } from "./StudyPage";
import { HttpError, isRetriableFailure } from "@/lib/api";
import type { StudyRestore } from "@/features/study/types";

const restoredStudy: StudyRestore = {
  id: "study-1", title: "Recovered study", language: "en", canvas_version: 0,
  messages: [], blocks: [], interactions: [], active_run: null, queued_runs: [],
  run_error: null, partial_chat: null, tool_activity: [], pending_jobs: [], action_chips: [],
  topic: null, sources: [], stream_cursor: 0,
};

function renderPage(cached?: StudyRestore) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (cached !== undefined) client.setQueryData(["study", "study-1"], cached);
  const view = render(
    <QueryClientProvider client={client}>
      <StudyPage studyId="study-1" />
    </QueryClientProvider>,
  );
  return { ...view, client };
}

test("a deleted study's URL still offers a way out", async () => {
  server.use(
    http.get("/studies/study-1", () => HttpResponse.json({ message: "not found" }, { status: 404 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  expect(await screen.findByRole("button", { name: "Back to home" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to home" }));
  expect(window.location.pathname).toBe("/");
});

test("a deleted study stops retrying and offers its way out immediately", async () => {
  expect(isRetriableFailure(new HttpError("not found", 404))).toBe(false);
  expect(isRetriableFailure(new HttpError("server blew up", 500))).toBe(true);
  expect(isRetriableFailure(new TypeError("network down"))).toBe(true);
});

test("the study route announces its loading state", async () => {
  server.use(
    http.get("/studies/study-1", async () => {
      await delay("infinite");
      return HttpResponse.json({});
    }),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  expect(await screen.findByRole("status")).toHaveTextContent("Loading study");
  expect(screen.queryByText("Loading study…")).not.toBeInTheDocument();
});

test("a study that is gone keeps navigation and a page heading", async () => {
  server.use(
    http.get("/studies/study-1", () => HttpResponse.json({ message: "not found" }, { status: 404 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  await screen.findByRole("button", { name: "Back to home" });
  expect(screen.getByRole("button", { name: "Open sidebar" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "This study could not be opened" })).toBeInTheDocument();
});

test("a temporary restore failure keeps the Study frame and can be retried", async () => {
  let requests = 0;
  server.use(
    http.get("/studies/study-1", () => {
      requests += 1;
      return requests <= 4
        ? HttpResponse.json({ message: "temporarily unavailable" }, { status: 503 })
        : HttpResponse.json(restoredStudy);
    }),
    http.get("/studies/study-1/events", () => new HttpResponse(null, { status: 204 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  expect(await screen.findByRole("button", { name: "Retry loading study" }, { timeout: 12000 })).toBeInTheDocument();
  expect(screen.getByRole("main", { name: "Study" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Open sidebar" })).toBeInTheDocument();
  expect(screen.queryByText("It may have been deleted.")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry loading study" }));
  await waitFor(() => expect(screen.getByText("Recovered study")).toBeInTheDocument());
  expect(requests).toBe(5);
}, 15000);

test("a failed background restore does not replace an already open Study", async () => {
  server.use(
    http.get("/studies/study-1", () => HttpResponse.json({ message: "offline" }, { status: 400 })),
    http.get("/studies/study-1/events", () => new HttpResponse(null, { status: 204 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  const { client } = renderPage(restoredStudy);

  await waitFor(() => expect(client.getQueryState(["study", "study-1"])?.status).toBe("error"));
  expect(screen.getByText("Recovered study")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Retry loading study" })).not.toBeInTheDocument();
});

test("a failed turn remains visible when its study is reopened", async () => {
  server.use(
    http.get("/studies/study-1", () => HttpResponse.json({
      ...restoredStudy,
      run_error: {
        run_id: "run-1",
        code: "interrupted",
        message: "The run was interrupted by a process restart.",
      },
      tool_activity: [{
        run_id: "run-1",
        steps: [{ event_seq: 1, tool_name: "compose_canvas" }],
      }],
      stream_cursor: 2,
    })),
    http.get("/studies/study-1/events", () => new HttpResponse(null, { status: 204 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("This turn failed");
  expect(alert).toHaveTextContent("Building the canvas");
  expect(alert).toHaveTextContent("The run was interrupted by a process restart.");
});
