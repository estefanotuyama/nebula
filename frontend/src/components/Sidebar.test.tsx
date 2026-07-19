import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { AppShell, type AppRoute } from "./AppShell";

const library = {
  topics: [{ id: "topic-1", name: "Algorithms", goal: "Understand sorting" }],
  studies: [
    { id: "study-1", title: "Sorting basics", language: "en", last_activity_at: "2026-07-19T12:00:00+00:00" },
  ],
};

function renderShell(route: AppRoute = { name: "home" }) {
  window.localStorage.removeItem("nebula.sidebar.collapsed");
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <AppShell route={route}>
        <div>content</div>
      </AppShell>
    </QueryClientProvider>,
  );
}

test("renders Recents and Topics sections from library data", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  renderShell();

  expect(await screen.findByText("Sorting basics")).toBeInTheDocument();
  expect(screen.getByText("Algorithms")).toBeInTheDocument();
  expect(screen.getByText("Recents")).toBeInTheDocument();
  expect(screen.getByText("Topics")).toBeInTheDocument();
});

test("deleting a study shows an undo toast that restores it", async () => {
  let deleted = false;
  let restored = false;
  server.use(
    http.get("/library", () => HttpResponse.json(library)),
    http.delete("/studies/study-1", () => {
      deleted = true;
      return HttpResponse.json({ id: "study-1", deleted: true });
    }),
    http.post("/studies/study-1/restore", () => {
      restored = true;
      return HttpResponse.json({ id: "study-1", deleted: false });
    }),
  );
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Delete study Sorting basics" }));

  await waitFor(() => expect(deleted).toBe(true));
  expect(await screen.findByText("Deleted Sorting basics")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(restored).toBe(true));
});

test("the wordmark navigates home", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  window.history.replaceState(null, "", "/topics/topic-1");
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Nebula" }));
  expect(window.location.pathname).toBe("/");
});
