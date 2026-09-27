import { render, screen } from "@testing-library/react";

import {
  ChatMarkdown,
  InlineMarkdown,
  PhraseMarkdown,
} from "@/components/Markdown";

const RENDERERS = [
  ["ChatMarkdown", ChatMarkdown],
  ["InlineMarkdown", InlineMarkdown],
  ["PhraseMarkdown", PhraseMarkdown],
] as const;

test.each(RENDERERS)(
  "%s typesets the Tutor's \\( \\) inline math",
  (_, Markdown) => {
    const { container } = render(
      <Markdown>{"a área por \\(2 \\times 2 = 4\\) unidades"}</Markdown>,
    );

    expect(container.querySelector(".katex")).not.toBeNull();
    expect(container.querySelector(".katex-display")).toBeNull();
    expect(container).not.toHaveTextContent("(2 \\times 2 = 4)");
    expect(container).toHaveTextContent("unidades");
  },
);

test.each(RENDERERS)("%s typesets \\[ \\] as display math", (_, Markdown) => {
  const { container } = render(
    <Markdown>{"Então:\n\\[\\frac{2}{3} = \\frac{8}{12}\\]"}</Markdown>,
  );

  expect(container.querySelector(".katex-display")).not.toBeNull();
  expect(container).not.toHaveTextContent("[\\frac{2}{3}");
});

test("display math in chat is not framed as a code block", () => {
  const { container } = render(<ChatMarkdown>{"\\[x^2\\]"}</ChatMarkdown>);

  expect(container.querySelector("pre")).toBeNull();
});

test.each(RENDERERS)("%s keeps dollar amounts as plain text", (_, Markdown) => {
  const { container } = render(
    <Markdown>{"The $20 ticket and $5 parking"}</Markdown>,
  );

  expect(container.querySelector(".katex")).toBeNull();
  expect(container).toHaveTextContent("The $20 ticket and $5 parking");
});

test("invalid LaTeX renders an inline error instead of throwing", () => {
  const { container } = render(
    <ChatMarkdown>{"broken \\(\\frac{1}{\\) math"}</ChatMarkdown>,
  );

  expect(container).toHaveTextContent("broken");
  expect(container).toHaveTextContent("math");
});

test("streamed chat text mounts only newly appended words, leaving code and math intact", () => {
  const { container, rerender } = render(
    <ChatMarkdown streaming>{"A lock is `SELECT 1` and \\(x^2\\) here"}</ChatMarkdown>,
  );
  const first = screen.getByText("lock");

  rerender(<ChatMarkdown streaming>{"A lock is `SELECT 1` and \\(x^2\\) here, and more"}</ChatMarkdown>);

  expect(screen.getByText("lock")).toBe(first);
  expect(screen.getByText("more")).toBeInTheDocument();
  expect(screen.getByText("SELECT 1")).toBeInTheDocument();
  expect(container.querySelector(".katex")).not.toBeNull();
});

test("settled chat text is not split into words", () => {
  render(<ChatMarkdown>{"A lock is a claim"}</ChatMarkdown>);

  expect(screen.getByText("A lock is a claim")).toBeInTheDocument();
});
