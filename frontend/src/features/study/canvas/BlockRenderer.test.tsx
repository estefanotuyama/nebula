import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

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
  expect(
    screen.getByRole("heading", { name: "The main idea" }),
  ).toBeInTheDocument();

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
        payload: {
          variant: "tip",
          title: "Remember",
          content: "Check the invariant.",
        },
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
        payload: {
          title: "Key points",
          items: [{ text: "One" }, { text: "Two" }],
        },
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

test("renders every catalog block payload", () => {
  const { rerender } = render(
    <BlockRenderer
      block={block("table", {
        columns: ["Term"],
        rows: [{ cells: ["Mutex"] }],
      })}
    />,
  );
  expect(screen.getByText("Mutex")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("comparison", {
        columns: [
          {
            label: "Mutex",
            items: [{ dimension: "Scope", value: "One owner" }],
          },
          {
            label: "Semaphore",
            items: [{ dimension: "Scope", value: "Many permits" }],
          },
        ],
      })}
    />,
  );
  expect(screen.getByText("Semaphore")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("timeline", {
        steps: [
          { label: "Request", description: "Ask for access." },
          { label: "Grant", description: "Receive access." },
        ],
      })}
    />,
  );
  expect(screen.getByText("Request")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("chart", {
        title: "Quadratic growth",
        chart_type: "function",
        series: [
          {
            label: "x squared",
            expression: "x ** 2",
            points: [
              { x: 0, y: 0 },
              { x: 1, y: 1 },
            ],
          },
        ],
      })}
    />,
  );
  expect(
    screen.getByRole("img", { name: "Quadratic growth" }),
  ).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("formula", {
        latex: "E = mc^2",
        description: "Energy and mass are related.",
      })}
    />,
  );
  expect(screen.getByText("Energy and mass are related.")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("image", {
        url: "/diagram.png",
        alt_text: "A pipeline diagram",
        explanation: "The data flows left to right.",
      })}
    />,
  );
  expect(
    screen.getByRole("img", { name: "A pipeline diagram" }),
  ).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("flow", {
        flow_type: "process",
        nodes: [
          { id: "start", label: "Start" },
          { id: "end", label: "End" },
        ],
        edges: [{ source: "start", target: "end" }],
      })}
    />,
  );
  expect(screen.getByText("Start")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("illustration", {
        title: "Diffusion",
        alt_text: "Particles spreading",
        description: "A visual metaphor.",
      })}
    />,
  );
  expect(screen.getByText("Diffusion")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("quiz", {
        question: "Which lock has one owner?",
        quiz_type: "multiple_choice",
        options: ["Mutex", "Semaphore"],
      })}
    />,
  );
  expect(screen.getByText("Which lock has one owner?")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("predict_reveal", {
        question: "What happens next?",
        answer: "The lock releases.",
      })}
      interaction={{
        event_id: "prediction-event",
        block_id: "predict_reveal-active",
        block_revision: 1,
        kind: "predict_reveal_flip",
        state: { revealed: true },
      }}
    />,
  );
  expect(screen.getByText("The lock releases.")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("worked_example", {
        title: "Acquire a lock",
        problem: "Protect a counter.",
        subgoals: [
          {
            label: "Acquire",
            steps: [{ action: "Lock", reasoning: "Exclude writers." }],
          },
        ],
        takeaway: "Protect the invariant.",
      })}
    />,
  );
  expect(screen.getByText("Protect the invariant.")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("misconception", {
        title: "Locks eliminate all bugs",
        wrong: "One lock fixes concurrency.",
        why_wrong: "Ordering still matters.",
        correct: "Protect each shared invariant.",
      })}
    />,
  );
  expect(
    screen.getByText("Protect each shared invariant."),
  ).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("analogy", {
        title: "A mutex as a key",
        base_domain: "A key cabinet",
        target_domain: "A critical section",
        mappings: [{ base: "Key", target: "Ownership" }],
        breaks: "Threads do not hold physical keys.",
      })}
    />,
  );
  expect(
    screen.getByText("Threads do not hold physical keys."),
  ).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block("plan", {
        title: "Concurrency plan",
        items: [
          {
            item_key: "locks",
            title: "Locks",
            objective: "Protect shared state",
            status: "not_started",
          },
        ],
      })}
    />,
  );
  expect(screen.getByText("Concurrency plan")).toBeInTheDocument();
});

test("renders numeric Cartesian axes with authored labels and legible tick density", async () => {
  const restoreResizeObserver = resizeObserverWithSize(640, 288);
  const sampledPoints = Array.from({ length: 25 }, (_, index) => ({
    x: -3 + index * 0.25,
    y: (-3 + index * 0.25) ** 2,
  }));
  try {
    const { rerender } = render(
      <BlockRenderer
        block={block("chart", {
          title: "Quadratic growth",
          chart_type: "function",
          x_label: "Input",
          y_label: "Output",
          series: [
            {
              label: "x squared",
              points: sampledPoints,
            },
          ],
        })}
      />,
    );

    const chart = screen.getByRole("img", { name: "Quadratic growth" });
    await waitFor(() => {
      expect(chart.querySelectorAll(".recharts-cartesian-axis")).toHaveLength(2);
    });
    expect(
      chart.querySelectorAll(".recharts-xAxis .recharts-cartesian-axis-tick").length,
    ).toBeLessThanOrEqual(8);
    expect(chart.querySelector(".recharts-line")).toHaveClass(
      "stroke-brand",
      "[&_.recharts-line-curve]:stroke-brand",
    );
    expect(chart.querySelector(".recharts-line-curve")).not.toHaveAttribute(
      "stroke",
      "var(--brand)",
    );
    expect(chart.querySelector(".recharts-line-dot")).toHaveClass("fill-brand", "stroke-brand");
    fireEvent.mouseOver(chart.querySelector(".recharts-surface")!, {
      clientX: 200,
      clientY: 100,
    });
    expect(chart.querySelector(".recharts-active-dot .recharts-dot")).toHaveClass(
      "fill-brand",
      "stroke-brand",
    );
    // Scoped to the plot: the block also renders its points as a table, whose first column header
    // is the same x label.
    expect(within(chart).getByText("Input")).toBeInTheDocument();
    expect(within(chart).getByText("Output")).toBeInTheDocument();

    rerender(
      <BlockRenderer
        block={{
          ...block("chart", {
            title: "Quadratic bars",
            chart_type: "bar",
            x_label: "Input",
            y_label: "Output",
            series: [{ label: "x squared", points: sampledPoints }],
          }),
          revision: 2,
        }}
      />,
    );
    const barChart = screen.getByRole("img", { name: "Quadratic bars" });
    await waitFor(() => {
      expect(barChart.querySelectorAll(".recharts-bar-rectangle")).toHaveLength(25);
    });
    expect(
      barChart.querySelectorAll(".recharts-xAxis .recharts-cartesian-axis-tick").length,
    ).toBeLessThanOrEqual(8);
  } finally {
    restoreResizeObserver();
  }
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
  expect(screen.getByRole("alert")).toHaveTextContent(
    "showing a structured fallback",
  );
  expect(
    screen.getByRole("heading", { name: "Fallback heading" }),
  ).toBeInTheDocument();
});

test("keeps illustration pending, degraded, and failed states visible", () => {
  const { rerender } = render(
    <BlockRenderer
      block={block(
        "illustration",
        {
          title: "Diffusion",
          alt_text: "Particles spreading",
          description: "A visual metaphor.",
        },
        "pending",
      )}
    />,
  );
  expect(screen.getByRole("status")).toHaveAttribute("aria-busy", "true");

  rerender(
    <BlockRenderer
      block={block(
        "flow",
        {
          flow_type: "process",
          nodes: [{ id: "start", label: "Structured fallback" }],
          edges: [],
        },
        "degraded",
        "illustration",
      )}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    "showing a structured fallback",
  );
  expect(screen.getByText("Structured fallback")).toBeInTheDocument();

  rerender(
    <BlockRenderer
      block={block(
        "illustration",
        {
          title: "Diffusion",
          alt_text: "Particles spreading",
          description: "A visual metaphor.",
        },
        "failed",
      )}
    />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Couldn’t produce the illustration",
  );
});

test("the block action pins the block and stays off the tab highway", () => {
  const pinned: string[] = [];
  render(
    <BlockRenderer
      block={block("text", { content: "A concise explanation.", style: "lead" })}
      onPinBlock={(id) => pinned.push(id)}
    />,
  );

  // Recents' row actions: visible, clickable, not a sequential stop. jsdom never synthesizes a
  // click from Enter on a native button, so activation is asserted by click; Tab-order is the
  // tabindex.
  const action = screen.getByRole("button", { name: "Ask about this" });
  action.focus();
  expect(action).toHaveFocus();
  expect(action).toHaveAttribute("tabindex", "-1");
  fireEvent.click(action);

  expect(pinned).toEqual(["text-active"]);
});

test("Ask about this uses contextual disclosure and stays visible while pinned", () => {
  const { rerender } = render(
    <BlockRenderer
      block={block("text", { content: "A concise explanation.", style: "lead" })}
      onPinBlock={() => undefined}
    />,
  );

  const action = screen.getByRole("button", { name: "Ask about this" });
  expect(action).toHaveClass("contextual-block-action");
  expect(action).not.toHaveClass("transition-opacity");
  expect(action.closest("[data-block-id]")).toHaveClass("contextual-block");
  expect(action.closest("[data-block-id]")).not.toHaveAttribute("data-pinned");

  rerender(
    <BlockRenderer
      block={block("text", { content: "A concise explanation.", style: "lead" })}
      onPinBlock={() => undefined}
      pinned
    />,
  );
  expect(action.closest("[data-block-id]")).toHaveAttribute("data-pinned", "true");
});

test("the block body is not a pin target", () => {
  const pinned: string[] = [];
  render(
    <BlockRenderer
      block={block("text", { content: "A concise explanation.", style: "lead" })}
      onPinBlock={(id) => pinned.push(id)}
    />,
  );

  fireEvent.click(screen.getByText("A concise explanation."));

  expect(pinned).toEqual([]);
});

test("a control inside a block does not also pin it", async () => {
  const pinned: string[] = [];
  const { rerender } = render(
    <BlockRenderer
      block={block("quiz", {
        question: "Which lock has one owner?",
        quiz_type: "multiple_choice",
        options: ["Mutex", "Semaphore"],
      })}
      onPinBlock={(id) => pinned.push(id)}
      onSubmitInteraction={() => Promise.resolve()}
    />,
  );

  fireEvent.click(screen.getByRole("radio", { name: "Mutex" }));
  fireEvent.click(screen.getByRole("button", { name: "Check" }));
  await waitFor(() =>
    expect(screen.queryByText("Submitting answer…")).not.toBeInTheDocument(),
  );
  expect(pinned).toEqual([]);

  // The plan half stands in for every in-block control, none of which guards itself.
  rerender(
    <BlockRenderer
      block={block("plan", {
        title: "Concurrency plan",
        plan_id: "plan-1",
        version: 1,
        status: "validated",
        items: [
          {
            item_key: "locks",
            title: "Locks",
            objective: "Protect shared state",
            status: "not_started",
          },
        ],
      })}
      onAcceptPlan={() => Promise.resolve()}
      onPinBlock={(id) => pinned.push(id)}
    />,
  );

  fireEvent.click(screen.getByRole("button", { name: "Accept plan" }));
  await waitFor(() => expect(screen.queryByText("Accepting…")).not.toBeInTheDocument());

  expect(pinned).toEqual([]);
});

function block(
  type: string,
  payload: Record<string, unknown>,
  status: "active" | "pending" | "degraded" | "failed" = "active",
  degradedFrom: string | null = null,
) {
  return {
    id: `${type}-${status}`,
    position: 0,
    type,
    revision: 1,
    status,
    semantic_label: type,
    payload,
    source_refs: [],
    degraded_from: degradedFrom,
  };
}

function resizeObserverWithSize(width: number, height: number): () => void {
  const original = globalThis.ResizeObserver;
  globalThis.ResizeObserver = class ResizeObserverWithSize {
    constructor(private readonly callback: ResizeObserverCallback) {}

    observe(target: Element): void {
      this.callback(
        [{ contentRect: { height, width }, target } as ResizeObserverEntry],
        this as unknown as ResizeObserver,
      );
    }

    unobserve(): void {
      return;
    }

    disconnect(): void {
      return;
    }
  } as unknown as typeof ResizeObserver;
  return () => {
    globalThis.ResizeObserver = original;
  };
}

// Two blocks wore identical amber: a misconception (a trap in the material, deliberate teaching
// content) and "This block could not be produced" (the software broke). On a canvas where blocks
// arrive mid-run, one colour cannot mean both.
test("a system failure does not wear the misconception's treatment", () => {
  const { rerender } = render(
    <BlockRenderer block={block("heading", { level: 1, text: "Hidden" }, "failed")} />,
  );

  const failure = screen.getByRole("alert");
  // It stops being the amber card the misconception wears and becomes chrome, with warning left on
  // the mark alone. A hue is not a distinction on its own either, so it carries an icon.
  expect(failure.className).not.toContain("bg-warning-soft");
  expect(failure.className).not.toContain("study-rose");
  expect(failure.querySelector("svg")).not.toBeNull();

  rerender(
    <BlockRenderer
      block={block("misconception", {
        title: "Locks eliminate all bugs",
        wrong: "One lock fixes concurrency.",
        why_wrong: "Ordering still matters.",
        correct: "Protect each shared invariant.",
      })}
    />,
  );

  const misconception = screen.getByText("The mistaken belief").closest(".bg-study-rose-soft");
  expect(misconception?.className).toContain("study-rose");
  expect(misconception?.className).not.toContain("warning");
});

test("the catalog renders inline emphasis rather than its asterisks", () => {
  const { rerender } = render(
    <BlockRenderer
      block={block("misconception", {
        title: "Locks eliminate all bugs",
        wrong: "One lock fixes *all* concurrency.",
        why_wrong: "Ordering still matters.",
        correct: "Protect each shared invariant.",
      })}
    />,
  );
  expect(screen.getByText("all").tagName).toBe("EM");

  rerender(
    <BlockRenderer
      block={block("timeline", {
        steps: [
          { label: "Request", description: "Ask for **exclusive** access." },
          { label: "Grant", description: "Receive access." },
        ],
      })}
    />,
  );
  expect(screen.getByText("exclusive").tagName).toBe("STRONG");

  rerender(
    <BlockRenderer
      block={block("code", {
        language: "python",
        code: "print('**not bold**')",
        explanation: "The call writes to *stdout*.",
      })}
    />,
  );
  expect(screen.getByText("stdout").tagName).toBe("EM");
  // Code is a payload, not prose: its asterisks are the program.
  expect(screen.getByText("print('**not bold**')")).toBeInTheDocument();
});
