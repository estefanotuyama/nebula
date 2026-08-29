import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { HomePage } from "@/pages/HomePage";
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
  // deleted rows out, and GET /studies/{id} 404s afterwards. An icon beside the row that opens
  // the study must therefore not be the whole gesture.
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

// useModalFocus restores focus to whatever opened the dialog, and for a delete that opener is the
// row's own trash icon, which unmounts with the row: .focus() on a detached node is a no-op, so
// focus landed on <body>. The only recovery is an 8s toast that is the last focusable in the
// document -- 30+ tab stops away for the seeded library, inside eight seconds.
test("deleting a study leaves focus on the undo that recovers it", async () => {
  server.use(
    http.get("/library", () => HttpResponse.json(library)),
    http.delete("/studies/study-1", () => HttpResponse.json({ id: "study-1", deleted: true })),
  );
  renderShell();

  await screen.findByText("Sorting basics");
  const trash = screen.getByRole("button", { name: "Delete study Sorting basics" });
  trash.focus();
  fireEvent.click(trash);
  const dialog = await screen.findByRole("dialog", { name: "Delete this study?" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

  const undo = await screen.findByRole("button", { name: "Undo" });
  await waitFor(() => expect(undo).toHaveFocus());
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
  const last = screen.getByRole("button", { name: /^Sorting basics/ });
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

function manyStudies(count: number) {
  return Array.from({ length: count }, (_, index) => ({
    id: `study-${index + 1}`,
    title: `Study number ${index + 1}`,
    language: "en",
    last_activity_at: new Date(Date.UTC(2026, 6, 19, 12, 0, count - index)).toISOString(),
  }));
}

test("Recents rests at twelve studies while search reaches the full library", async () => {
  server.use(
    http.get("/library", () => HttpResponse.json({ topics: [], studies: manyStudies(15) })),
  );
  renderShell();

  expect(await screen.findByText("Study number 1")).toBeInTheDocument();
  expect(screen.getByText("Study number 12")).toBeInTheDocument();
  expect(screen.queryByText("Study number 13")).not.toBeInTheDocument();

  fireEvent.change(screen.getByRole("textbox", { name: "Search the library" }), {
    target: { value: "Study number 15" },
  });
  expect(screen.getByText("Study number 15")).toBeInTheDocument();
});

test("the search field narrows Recents and says when nothing matches", async () => {
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [],
        studies: [
          ...manyStudies(2),
          {
            id: "study-99",
            title: "Commit ordering",
            language: "en",
            last_activity_at: "2026-07-19T12:00:00+00:00",
          },
        ],
      }),
    ),
  );
  renderShell();

  const search = await screen.findByRole("textbox", { name: "Search the library" });
  fireEvent.change(search, { target: { value: "commit" } });

  expect(screen.getByText("Commit ordering")).toBeInTheDocument();
  expect(screen.queryByText("Study number 1")).not.toBeInTheDocument();

  fireEvent.change(search, { target: { value: "nothing like this" } });
  expect(screen.getByText("No studies match that search")).toBeInTheDocument();
});

// Titles are model-assigned and collide: the seeded library shows three rows literally called
// "Untitled study" and three called "A clear starting point", two of them nine minutes apart. Sort
// order encodes recency only relatively, and a title filter cannot separate identical titles.
test("Recents tells same-titled studies apart by when each was last active", async () => {
  const minutesAgo = (minutes: number) =>
    new Date(Date.now() - minutes * 60_000).toISOString();
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [],
        studies: [
          { id: "a", title: "Untitled study", language: "en", last_activity_at: minutesAgo(9) },
          { id: "b", title: "Untitled study", language: "en", last_activity_at: minutesAgo(200) },
          { id: "c", title: "Untitled study", language: "en", last_activity_at: minutesAgo(2 * 1_440) },
        ],
      }),
    ),
  );
  renderShell();

  expect(await screen.findAllByText("Untitled study")).toHaveLength(3);
  expect(screen.getByRole("button", { name: "Untitled study 9m" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Untitled study 3h" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Untitled study 2d" })).toBeInTheDocument();
});

// Title + stamp + pencil + trash on one 240px line packed the name the list exists to show.
// The stamp still has to be in the row (colliding titles) and the actions stay visible at rest;
// they just cannot share the title's line.
test("a Recents title sits on its own line, with the stamp below it", async () => {
  const minutesAgo = (minutes: number) =>
    new Date(Date.now() - minutes * 60_000).toISOString();
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [],
        studies: [
          { id: "a", title: "Untitled study", language: "en", last_activity_at: minutesAgo(9) },
        ],
      }),
    ),
  );
  renderShell();

  const open = await screen.findByRole("button", { name: "Untitled study 9m" });
  expect(open).toHaveTextContent(/^Untitled study$/);
  const row = open.closest("li");
  expect(row).not.toBeNull();
  expect(within(row!).getByText("9m")).toBeInTheDocument();
  expect(within(row!).getByRole("button", { name: "Rename study Untitled study" })).toBeInTheDocument();
  expect(within(row!).getByRole("button", { name: "Delete study Untitled study" })).toBeInTheDocument();
});

test("library row actions use progressive disclosure without losing keyboard reach", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  renderShell();

  await screen.findByText("Sorting basics");
  const rename = screen.getByRole("button", { name: "Rename study Sorting basics" });
  const trash = screen.getByRole("button", { name: "Delete study Sorting basics" });
  const topicTrash = screen.getByRole("button", { name: "Delete topic Algorithms" });
  for (const action of [rename, trash, topicTrash]) {
    expect(action).toHaveClass("contextual-row-action");
    expect(action).not.toHaveClass("transition-opacity");
    expect(action.closest("li")).toHaveClass("contextual-row");
    action.focus();
    expect(action).toHaveFocus();
  }
});

test("a study can be renamed from the row it lives on, and Escape abandons it", async () => {
  let renamed: string | null = null;
  server.use(
    http.get("/library", () => HttpResponse.json(library)),
    http.patch("/studies/study-1", async ({ request }) => {
      const body = (await request.json()) as { title: string };
      renamed = body.title;
      return HttpResponse.json({ id: "study-1", title: body.title });
    }),
  );
  renderShell();

  await screen.findByText("Sorting basics");
  fireEvent.click(screen.getByRole("button", { name: "Rename study Sorting basics" }));

  const abandoned = screen.getByRole("textbox", { name: "Study title" });
  fireEvent.change(abandoned, { target: { value: "Never mind" } });
  fireEvent.keyDown(abandoned, { key: "Escape" });
  fireEvent.blur(abandoned);
  await waitFor(() => expect(screen.getByText("Sorting basics")).toBeInTheDocument());
  expect(renamed).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Rename study Sorting basics" }));
  const field = screen.getByRole("textbox", { name: "Study title" });
  fireEvent.change(field, { target: { value: "  Merge sort  " } });
  fireEvent.keyDown(field, { key: "Enter" });
  fireEvent.blur(field);

  await waitFor(() => expect(renamed).toBe("Merge sort"));
});

// The field sat above both lists and filtered one of them: typing "photo" narrowed Recents while
// every topic stayed put, with nothing saying why. Topics are rows in the same library.
test("the library search narrows topics as well as studies", async () => {
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [
          { id: "topic-1", name: "Algorithms", goal: "Understand sorting" },
          { id: "topic-2", name: "Photosynthesis", goal: "Understand leaves" },
        ],
        studies: [
          { id: "study-1", title: "Sorting basics", language: "en", last_activity_at: "2026-07-19T12:00:00+00:00" },
          { id: "study-2", title: "Photosystem II", language: "en", last_activity_at: "2026-07-19T11:00:00+00:00" },
        ],
      }),
    ),
  );
  renderShell();

  const search = await screen.findByRole("textbox", { name: "Search the library" });
  fireEvent.change(search, { target: { value: "photo" } });

  expect(screen.getByText("Photosynthesis")).toBeInTheDocument();
  expect(screen.getByText("Photosystem II")).toBeInTheDocument();
  expect(screen.queryByText("Algorithms")).not.toBeInTheDocument();
  expect(screen.queryByText("Sorting basics")).not.toBeInTheDocument();

  fireEvent.change(search, { target: { value: "nothing like this" } });
  expect(screen.getByText("No topics match that search")).toBeInTheDocument();
});

// The rail is 240px, so a long model-assigned name can still overflow the title line. The stamp
// tells the learner *which* row; the native title is what hands back *what* it is called.
test("a row hands back the title its width cuts off", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  renderShell();

  expect(await screen.findByRole("button", { name: /^Sorting basics/ })).toHaveAttribute(
    "title",
    "Sorting basics",
  );
});

test("a library still loading says nothing about being empty", async () => {
  let release: (() => void) | undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  server.use(
    http.get("/library", async () => {
      await held;
      return HttpResponse.json(library);
    }),
  );
  renderShell();

  // The claim is about a library nobody has read yet, so it is a claim the product cannot make.
  expect(await screen.findByTestId("library-loading")).toBeInTheDocument();
  expect(screen.queryByText("Your studies will appear here")).not.toBeInTheDocument();

  release?.();
  expect(await screen.findByText("Sorting basics")).toBeInTheDocument();
  expect(screen.queryByTestId("library-loading")).not.toBeInTheDocument();
});

// Measured: Topics started 2.1 screens below an uncapped Recents list, and the only retrieval
// key was the title the model assigned. Durable structure has to come first, and a search has
// to match the words a learner actually knows -- a topic's name and goal -- not only a heading.
test("the library leads with topics, and search matches more than a model-assigned title", async () => {
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [{ id: "topic-1", name: "Unit 3", goal: "How photosynthesis stores energy" }],
        studies: [
          ...manyStudies(15),
          {
            id: "study-untitled",
            title: "A clear starting point",
            language: "en",
            last_activity_at: "2026-07-19T10:00:00+00:00",
          },
        ],
      }),
    ),
  );
  renderShell();

  expect(await screen.findByText("Unit 3")).toBeInTheDocument();
  const topics = screen.getByText("Topics");
  const recents = screen.getByText("Recents");
  expect(topics.compareDocumentPosition(recents) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  expect(screen.getByText("Study number 12")).toBeInTheDocument();
  expect(screen.queryByText("Study number 15")).not.toBeInTheDocument();

  fireEvent.change(screen.getByRole("textbox", { name: "Search the library" }), {
    target: { value: "photosynthesis" },
  });
  expect(screen.getByText("Unit 3")).toBeInTheDocument();
  expect(screen.queryByText("A clear starting point")).not.toBeInTheDocument();
  expect(screen.queryByText("Study number 1")).not.toBeInTheDocument();
});

test("the first tab stop bypasses the library instead of walking it", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  renderShell();
  await screen.findByText("Sorting basics");

  // Every study used to contribute three stops (open, rename, delete) ahead of the page's own
  // content. The actions left the highway; the walk still grows with use. WCAG 2.4.1 asks for a
  // way past a repeated block; there was none.
  const focusable = [
    ...document.querySelectorAll('a[href], button, input, [tabindex]:not([tabindex="-1"])'),
  ];
  const skip = screen.getByRole("link", { name: "Skip to content" });
  expect(focusable[0]).toBe(skip);

  // The target only has to be focusable. It is not a <main>: every page renders its own landmark,
  // and a second one wrapped around them would nest landmarks.
  const target = document.querySelector<HTMLElement>("#page-content");
  expect(skip.getAttribute("href")).toBe("#page-content");
  expect(target?.tabIndex).toBe(-1);
  expect(target?.textContent).toContain("content");
});

function sequentialStops(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>("a[href], button, input, textarea, select, [tabindex]")].filter(
    (element) => element.tabIndex >= 0 && !element.hasAttribute("disabled"),
  );
}

// Skip-to-content is the first stop and only shortens *forward* travel. From the composer, the
// reverse path used to land on Delete of the last Recents row, and every row was three sequential
// stops (open, rename, delete).
test("Shift+Tab from the home composer does not land on a Delete control", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  window.localStorage.removeItem("nebula.sidebar.collapsed");
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <AppShell route={{ name: "home" }}>
        <HomePage />
      </AppShell>
    </QueryClientProvider>,
  );

  await screen.findAllByText("Sorting basics");
  const composer = screen.getByRole("textbox", { name: "Ask a question or name a topic" });
  composer.focus();
  expect(composer).toHaveFocus();

  const rename = screen.getByRole("button", { name: "Rename study Sorting basics" });
  const trash = screen.getByRole("button", { name: "Delete study Sorting basics" });
  const topicTrash = screen.getByRole("button", { name: "Delete topic Algorithms" });
  const stops = sequentialStops();
  const previous = stops[stops.indexOf(composer) - 1];
  expect(previous).toBeDefined();
  expect(previous).not.toHaveAccessibleName(/^Delete /);
  expect(previous).toHaveAccessibleName(/^Sorting basics/);
  expect(stops).not.toContain(rename);
  expect(stops).not.toContain(trash);
  expect(stops).not.toContain(topicTrash);
});

test("Home stays passive on load and New study explicitly focuses its composer", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  window.localStorage.removeItem("nebula.sidebar.collapsed");
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <AppShell route={{ name: "home" }}>
        <HomePage />
      </AppShell>
    </QueryClientProvider>,
  );

  await screen.findAllByText("Sorting basics");
  const composer = screen.getByRole("textbox", { name: "Ask a question or name a topic" });
  expect(composer).not.toHaveFocus();
  expect(composer).not.toHaveAttribute("autofocus");

  fireEvent.click(screen.getByRole("button", { name: "New study" }));
  await waitFor(() => expect(composer).toHaveFocus());
});

test("returning Home offers one quiet continuation anchor for the most recent study", async () => {
  server.use(
    http.get("/library", () =>
      HttpResponse.json({
        topics: [],
        studies: [
          { id: "older", title: "Older study", language: "en", last_activity_at: "2026-07-18T12:00:00Z" },
          { id: "recent", title: "Most recent study", language: "en", last_activity_at: "2026-07-19T12:00:00Z" },
        ],
      }),
    ),
  );
  window.localStorage.removeItem("nebula.sidebar.collapsed");
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <AppShell route={{ name: "home" }}>
        <HomePage />
      </AppShell>
    </QueryClientProvider>,
  );

  const home = await screen.findByRole("main", { name: "Nebula" });
  expect(await within(home).findByRole("button", { name: "Continue: Most recent study" })).toBeInTheDocument();
  expect(within(home).queryByRole("button", { name: "Continue: Older study" })).not.toBeInTheDocument();
});

test("library row actions stay off the tab highway and are reached with arrows", async () => {
  server.use(http.get("/library", () => HttpResponse.json(library)));
  renderShell();

  await screen.findByText("Sorting basics");
  const open = screen.getByRole("button", { name: /^Sorting basics/ });
  const rename = screen.getByRole("button", { name: "Rename study Sorting basics" });
  const trash = screen.getByRole("button", { name: "Delete study Sorting basics" });

  open.focus();
  fireEvent.keyDown(open, { key: "ArrowRight" });
  expect(rename).toHaveFocus();
  fireEvent.keyDown(rename, { key: "ArrowRight" });
  expect(trash).toHaveFocus();
  fireEvent.keyDown(trash, { key: "ArrowRight" });
  expect(open).toHaveFocus();
  fireEvent.keyDown(open, { key: "ArrowLeft" });
  expect(trash).toHaveFocus();
});
