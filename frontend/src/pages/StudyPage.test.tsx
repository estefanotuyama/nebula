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

test("the study route loads into its own layout, not a debug string on a black screen", async () => {
  // The other route already ships a layout-matched skeleton; this one -- where the learner spends
  // all their time -- printed 14px of muted grey in the corner of an otherwise empty screen.
  server.use(
    http.get("/studies/study-1", async () => {
      await delay("infinite");
      return HttpResponse.json({});
    }),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  renderPage();

  // role="status" takes no name from its content, so the announcement is asserted as text.
  expect(await screen.findByRole("status")).toHaveTextContent("Loading study");
  expect(screen.queryByText("Loading study…")).not.toBeInTheDocument();

  // Same frame as the loaded study: top bar, rail, canvas, clipped rather than scrolled.
  expect(screen.getByRole("main", { name: "Study" })).toHaveClass(
    "flex",
    "h-dvh",
    "flex-col",
    "overflow-hidden",
  );
});

// The way-out shipped; the screen around it did not. A deleted study gave a black field with one
// 14px sentence and a small button -- no top bar, no route to the library -- while the loading state
// three lines away renders the study's own frame. And the sentence was `text-warning`: amber is this
// project's "the software broke", and a study the learner deleted is an expected outcome.
test("a study that is gone keeps a frame, a heading, and the system's amber out of it", async () => {
  server.use(
    http.get("/studies/study-1", () => HttpResponse.json({ message: "not found" }, { status: 404 })),
  );
  window.history.replaceState(null, "", "/studies/study-1");
  const { container } = renderPage();

  await screen.findByRole("button", { name: "Back to home" });
  expect(screen.getByRole("button", { name: "Open sidebar" })).toBeInTheDocument();
  // The heading tier this state got was `text-base font-medium` -- 16px system sans, the canvas's
  // sub-part tier, and smaller than the 18px body text on the canvas. It is a page title, so it
  // takes the one treatment every page title in the app takes (UX.md 1.2).
  expect(screen.getByRole("heading", { name: "This study could not be opened" })).toHaveClass(
    "serif",
    "text-3xl",
    "tracking-tight",
  );
  expect(container.querySelector(".text-warning")).toBeNull();
});
