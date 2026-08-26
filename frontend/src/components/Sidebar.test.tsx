import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { AppShell, type AppRoute } from "./AppShell";
import { useAppShell } from "./appShellContext";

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

test("the trash icon asks before it deletes, and the answer can be no", async () => {
  // The only recovery the product has is an 8s toast: no trash route exists, /library filters
  // deleted rows out, and GET /studies/{id} 404s afterwards. A hover-revealed icon 8px from the
  // row that opens the study must therefore not be the whole gesture.
  let deleted = false;
  server.use(
    http.get("/library", () => HttpResponse.json(library)),
    http.delete("/studies/study-1", () => {
      deleted = true;
      return HttpResponse.json({ id: "study-1", deleted: true });
    }),
  );
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Delete study Sorting basics" }));

  const dialog = await screen.findByRole("dialog", { name: "Delete this study?" });
  expect(deleted).toBe(false);

  fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(deleted).toBe(false);
  expect(screen.getByText("Sorting basics")).toBeInTheDocument();
});

test("confirming the dialog deletes and shows an undo toast that restores it", async () => {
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
  const dialog = await screen.findByRole("dialog", { name: "Delete this study?" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

  await waitFor(() => expect(deleted).toBe(true));
  expect(await screen.findByText("Deleted Sorting basics")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  await waitFor(() => expect(restored).toBe(true));
});

test("Escape dismisses the delete confirmation without deleting", async () => {
  let deleted = false;
  server.use(
    http.get("/library", () => HttpResponse.json(library)),
    http.delete("/studies/study-1", () => {
      deleted = true;
      return HttpResponse.json({ id: "study-1", deleted: true });
    }),
  );
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Delete study Sorting basics" }));
  await screen.findByRole("dialog", { name: "Delete this study?" });

  fireEvent.keyDown(window, { key: "Escape" });
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(deleted).toBe(false);
});

test("the wordmark navigates home", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  window.history.replaceState(null, "", "/topics/topic-1");
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Nebula" }));
  expect(window.location.pathname).toBe("/");
});

function OverlayHost() {
  const { openSidebar } = useAppShell();
  return (
    <>
      <button onClick={openSidebar} type="button">
        Open sidebar
      </button>
      <button type="button">Behind the drawer</button>
    </>
  );
}

function renderStudyShell() {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <AppShell route={{ name: "study", studyId: "study-1" }}>
        <OverlayHost />
      </AppShell>
    </QueryClientProvider>,
  );
}

// Measured before the fix: with the drawer open on a 34-block study the page held 73 tab stops and
// the drawer's own first item was stop 54, so reaching the library meant tabbing through the
// content the drawer was covering.
test("the overlay sidebar takes focus, keeps it, and gives it back", async () => {
  renderStudyShell();
  const opener = screen.getByRole("button", { name: "Open sidebar" });
  // jsdom's click does not focus the control the way a browser's does, and the restore target is
  // whatever held focus when the drawer opened.
  opener.focus();
  fireEvent.click(opener);

  const drawer = await screen.findByRole("dialog", { name: "Library" });
  await screen.findByText("Sorting basics");
  expect(drawer).toContainElement(document.activeElement as HTMLElement);

  const first = screen.getByRole("button", { name: "Nebula" });
  const last = screen.getByRole("button", { name: "Delete topic Algorithms" });
  last.focus();
  fireEvent.keyDown(document, { key: "Tab" });
  expect(first).toHaveFocus();

  fireEvent.keyDown(first, { key: "Tab", shiftKey: true });
  expect(last).toHaveFocus();

  fireEvent.keyDown(window, { key: "Escape" });
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(opener).toHaveFocus();
});

// The drawer is bg-bg-elev and the chat rail behind it is bg-bg-elev, so with no scrim the chat text
// stayed fully bright behind it, sliced mid-word.
test("the overlay sidebar dims the page behind it", async () => {
  const { container } = renderStudyShell();
  fireEvent.click(screen.getByRole("button", { name: "Open sidebar" }));
  await screen.findByRole("dialog", { name: "Library" });

  const scrim = container.querySelector('[aria-hidden="true"].absolute.inset-0');
  expect(scrim).toHaveClass("bg-bg-deep/70");
});
