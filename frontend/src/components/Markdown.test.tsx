import { render } from "@testing-library/react";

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

test("streamed text never shows markup that the finished text hides", () => {
  const full = "Close: that is what the **attention weights** tell you. \\(W_Q\\) is `a**b`, so:\n\\[x^2\\]\n**Done** now.";

  for (let length = 1; length <= full.length; length += 1) {
    const { container, unmount } = render(<ChatMarkdown streaming>{full.slice(0, length)}</ChatMarkdown>);
    const prose = [...container.querySelectorAll("p")].map((p) => {
      const copy = p.cloneNode(true) as HTMLElement;
      copy.querySelectorAll("code, .katex").forEach((node) => node.remove());
      return copy.textContent;
    });
    expect(prose.join(" ")).not.toMatch(/\*|\\/);
    expect(container.querySelector(".katex-error")).toBeNull();
    unmount();
  }
});
