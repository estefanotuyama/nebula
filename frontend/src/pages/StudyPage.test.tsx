import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { delay, http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { StudyPage } from "./StudyPage";
import { HttpError, isRetriableFailure } from "@/lib/api";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <StudyPage studyId="study-1" />
    </QueryClientProvider>,
  );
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
