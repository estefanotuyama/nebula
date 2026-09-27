import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { Composer } from "./Composer";

test("Enter submits and Shift+Enter does not", () => {
  const onSubmit = vi.fn();
  render(<Composer onSubmit={onSubmit} placeholder="Ask a question" />);
  const textarea = screen.getByRole("textbox", { name: "Ask a question" });

  fireEvent.change(textarea, { target: { value: "hello" } });
  fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
  expect(onSubmit).not.toHaveBeenCalled();

  fireEvent.keyDown(textarea, { key: "Enter" });
  expect(onSubmit).toHaveBeenCalledWith("hello");
});

test("send is disabled until there is content", () => {
  render(<Composer onSubmit={vi.fn()} placeholder="Ask a question" />);
  const send = screen.getByRole("button", { name: "Send message" });
  expect(send).toBeDisabled();

  fireEvent.change(screen.getByRole("textbox", { name: "Ask a question" }), { target: { value: "x" } });
  expect(send).toBeEnabled();
});

test("send is enabled with no content when canSubmitEmpty is set", () => {
  render(<Composer canSubmitEmpty onSubmit={vi.fn()} placeholder="Ask a question" />);
  expect(screen.getByRole("button", { name: "Send message" })).toBeEnabled();
});

test("a disabled composer blocks button and keyboard submission", () => {
  const onSubmit = vi.fn();
  render(<Composer disabled onSubmit={onSubmit} placeholder="Wait for the tutor to finish this turn" />);
  const textarea = screen.getByRole("textbox", { name: "Wait for the tutor to finish this turn" });

  expect(textarea).toBeDisabled();
  expect(textarea.closest("form")).toHaveAttribute("aria-busy", "true");
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();

  fireEvent.change(textarea, { target: { value: "interrupt" } });
  fireEvent.keyDown(textarea, { key: "Enter" });
  fireEvent.submit(textarea.closest("form")!);

  expect(onSubmit).not.toHaveBeenCalled();
});

test("renders chips and removes them", () => {
  const onRemove = vi.fn();
  render(
    <Composer
      chips={[
        {
          id: "a",
          kind: "remove",
          label: "deck.pdf",
          onRemove,
          visibility: "always",
        },
      ]}
      onSubmit={vi.fn()}
      placeholder="Ask a question"
    />,
  );
  expect(screen.getByText("deck.pdf")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Remove deck.pdf" }));
  expect(onRemove).toHaveBeenCalledTimes(1);
});

test("wires the attach control to onAttach", () => {
  const onAttach = vi.fn();
  render(<Composer onAttach={onAttach} onSubmit={vi.fn()} placeholder="Ask a question" />);
  const file = new File(["x"], "deck.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText("Attach a slide deck or PDF"), { target: { files: [file] } });
  expect(onAttach).toHaveBeenCalledWith(file);
});

test("a Study composer forwards every selected attachment", () => {
  const onAttach = vi.fn();
  render(
    <Composer
      multipleAttachments
      onAttach={onAttach}
      onSubmit={vi.fn()}
      placeholder="Ask a question"
    />,
  );
  const first = new File(["first"], "first.pdf", { type: "application/pdf" });
  const second = new File(["second"], "second.pptx", {
    type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  });
  const input = screen.getByLabelText("Attach a slide deck or PDF");

  fireEvent.change(input, { target: { files: [first, second] } });

  expect(input).toHaveAttribute("multiple");
  expect(onAttach).toHaveBeenNthCalledWith(1, first);
  expect(onAttach).toHaveBeenNthCalledWith(2, second);
});

test("clears the textarea after a successful submit", async () => {
  render(<Composer onSubmit={() => Promise.resolve()} placeholder="Ask a question" />);
  const textarea = screen.getByRole("textbox", { name: "Ask a question" }) as HTMLTextAreaElement;
  fireEvent.change(textarea, { target: { value: "hello" } });
  fireEvent.keyDown(textarea, { key: "Enter" });
  await waitFor(() => expect(textarea.value).toBe(""));
});

test("a click that lands on Stop the instant it replaces Send does not stop the turn", async () => {
  const onStop = vi.fn();
  render(<Composer onStop={onStop} onSubmit={vi.fn()} placeholder="Wait for the tutor…" />);
  const stop = screen.getByRole("button", { name: "Stop the tutor" });

  fireEvent.click(stop);
  expect(onStop).not.toHaveBeenCalled();

  await new Promise((resolve) => setTimeout(resolve, 400));
  fireEvent.click(stop);
  expect(onStop).toHaveBeenCalledOnce();
});

test("an optimistic submit clears at once and restores the exact draft when it fails", async () => {
  let fail: (() => void) | undefined;
  const onSubmit = vi.fn(
    () =>
      new Promise<void>((_, reject) => {
        fail = () => reject(new Error("offline"));
      }),
  );
  render(<Composer onSubmit={onSubmit} optimistic placeholder="Ask a question" />);
  const textarea = screen.getByRole("textbox", { name: "Ask a question" });
  fireEvent.change(textarea, { target: { value: "  hello  " } });
  fireEvent.keyDown(textarea, { key: "Enter" });

  expect(onSubmit).toHaveBeenCalledWith("hello");
  expect(textarea).toHaveValue("");

  fail?.();
  await waitFor(() => expect(textarea).toHaveValue("  hello  "));
});

test("a pending send keeps its name and stays unavailable while it works", () => {
  render(<Composer busy onSubmit={vi.fn()} placeholder="Ask a question" />);
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
});

function stubReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: reduce, media: query }));
}

test("rolling hints draw over an empty field without replacing its accessible placeholder", () => {
  stubReducedMotion(false);
  vi.useFakeTimers();
  try {
    render(<Composer hints={["Explain TCP", "Teach me SQL joins"]} onSubmit={vi.fn()} placeholder="Ask a question" />);
    const textarea = screen.getByRole("textbox", { name: "Ask a question" });
    expect(textarea).toHaveAttribute("placeholder", "Ask a question");
    expect(screen.getByText("Explain TCP").closest("[aria-hidden='true']")).not.toBeNull();

    act(() => vi.advanceTimersByTime(2600));
    expect(screen.getByText("Teach me SQL joins")).toBeInTheDocument();

    fireEvent.focus(textarea);
    expect(screen.queryByText("Teach me SQL joins")).not.toBeInTheDocument();
  } finally {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});

test("rolling hints hold still for reduced motion", () => {
  stubReducedMotion(true);
  vi.useFakeTimers();
  try {
    render(<Composer hints={["Explain TCP", "Teach me SQL joins"]} onSubmit={vi.fn()} placeholder="Ask a question" />);
    act(() => vi.advanceTimersByTime(2600));
    expect(screen.getByText("Explain TCP")).toBeInTheDocument();
    expect(screen.queryByText("Teach me SQL joins")).not.toBeInTheDocument();
  } finally {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});
