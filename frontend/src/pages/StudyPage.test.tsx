import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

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
  // A soft-deleted study 404s, and the study route never docks the sidebar, so this screen was the
  // only one in the app rendering no navigation at all.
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
  // React Query retried the 404 three times before isError flipped, so a bookmarked deleted study
  // sat on "Loading study…" for ~7s with no way out -- and indefinitely in a backgrounded tab,
  // where retries pause. A 404 will never succeed; only a 5xx or a network failure is worth a retry.
  expect(isRetriableFailure(new HttpError("not found", 404))).toBe(false);
  expect(isRetriableFailure(new HttpError("server blew up", 500))).toBe(true);
  expect(isRetriableFailure(new TypeError("network down"))).toBe(true);
});
