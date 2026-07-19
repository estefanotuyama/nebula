import { render, screen } from "@testing-library/react";

import { BlockRenderer } from "./BlockRenderer";

test("renders each starter block type", () => {
  const { rerender } = render(
    <BlockRenderer
      block={{
        id: "heading",
        position: 0,
        type: "heading",
        revision: 1,
        status: "active",
        semantic_label: "Heading",
        payload: { level: 1, text: "The main idea" },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByRole("heading", { name: "The main idea" })).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={{
        id: "text",
        position: 1,
        type: "text",
        revision: 1,
        status: "active",
        semantic_label: "Text",
        payload: { content: "A concise explanation.", style: "lead" },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByText("A concise explanation.")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={{
        id: "callout",
        position: 2,
        type: "callout",
        revision: 1,
        status: "active",
        semantic_label: "Callout",
        payload: { variant: "tip", title: "Remember", content: "Check the invariant." },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByText("Check the invariant.")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={{
        id: "points",
        position: 3,
        type: "key_points",
        revision: 1,
        status: "active",
        semantic_label: "Points",
        payload: { title: "Key points", items: [{ text: "One" }, { text: "Two" }] },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByText("One")).toBeInTheDocument();
  expect(screen.getByText("Two")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={{
        id: "code",
        position: 4,
        type: "code",
        revision: 1,
        status: "active",
        semantic_label: "Code",
        payload: { language: "python", code: "print('hello')" },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByText("print('hello')")).toBeInTheDocument();
});

test("keeps failed and degraded block states visible", () => {
  const { rerender } = render(
    <BlockRenderer
      block={{
        id: "failed",
        position: 0,
        type: "heading",
        revision: 1,
        status: "failed",
        semantic_label: "Failed",
        payload: { level: 1, text: "Hidden" },
        source_refs: [],
        degraded_from: null,
      }}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("could not be produced");

  rerender(
    <BlockRenderer
      block={{
        id: "degraded",
        position: 0,
        type: "heading",
        revision: 1,
        status: "degraded",
        semantic_label: "Degraded",
        payload: { level: 1, text: "Fallback heading" },
        source_refs: [],
        degraded_from: "illustration",
      }}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("showing a structured fallback");
  expect(screen.getByRole("heading", { name: "Fallback heading" })).toBeInTheDocument();
});
