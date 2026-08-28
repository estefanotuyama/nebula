import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { Composer } from "@/components/Composer";
import { PlanBlock } from "@/features/study/blocks/PlanBlock";
import { PredictRevealBlock } from "@/features/study/blocks/PredictRevealBlock";
import type { CanvasBlock, TopicDashboard } from "@/features/study/types";
import { TopicPage } from "@/pages/TopicPage";
import { server } from "@/test/server";

import { Button } from "./button";

// UX.md 1.3: filled primaries share one hover (brighten to brand-strong), one press (fg-secondary),
// and a 150ms colour transition. Three class strings existed: TopicPage dimmed with opacity-90,
// Plan/PredictReveal brightened, Composer send had no hover at all.
const PRIMARY_HOVER = ["hover:bg-brand-strong", "active:bg-fg-secondary"] as const;
const PRIMARY_MOTION = ["transition-colors", "duration-150", "ease-out"] as const;
const CHROME_DISABLED = ["disabled:bg-surface-3", "disabled:text-fg-faint"] as const;
const CANVAS_DISABLED = "disabled:opacity-60";

const CALL_SITES = [
  "pages/TopicPage.tsx",
  "features/study/blocks/PlanBlock.tsx",
  "features/study/blocks/PredictRevealBlock.tsx",
  "components/Composer.tsx",
];

test("a filled primary is not a class string per surface", () => {
  expect(localFilledPrimaries()).toEqual([]);
});

test.each(CALL_SITES)("%s imports the shared button", (relative) => {
  const source = readFileSync(join(SRC, relative), "utf8");

  expect(source).toMatch(/from "@\/components\/ui\/button"/);
});

test("the primitive does not opt out of the base focus ring", () => {
  render(<Button>Go</Button>);

  expect(screen.getByRole("button").className).not.toMatch(/outline-none/);
});

test("a filled primary's focus indicator is distinguishable from its fill", () => {
  // --color-ring is --fg; the primary is bg-fg. A 1px flush halo in the ring token is the fill
  // itself, which is what happened when Tab left the composer textarea for Send.
  const css = readFileSync(join(SRC, "styles/globals.css"), "utf8");
  const primitive = readFileSync(join(SRC, "components/ui/button.tsx"), "utf8");

  expect(primitive).toMatch(/primary:\s*"bg-fg\b/);

  const override = /button\.bg-fg:focus-visible\s*\{([^}]*)\}/.exec(css)?.[1] ?? "";
  const token = /outline-color:\s*var\((--[a-z0-9-]+)\)/.exec(override)?.[1];

  expect(token).toBeTruthy();
  expect(["--color-ring", "--fg", "--nebula-accent", "--ring"]).not.toContain(token);
});

test.each([
  ["Continue: Application", continueButton],
  ["Accept plan", acceptButton],
  ["Reveal answer", revealButton],
  ["Send message", sendButton],
])("%s brightens on hover rather than dimming", async (_name, renderButton) => {
  const button = await renderButton();

  expect(button).toHaveClass(...PRIMARY_HOVER, ...PRIMARY_MOTION);
  expect(button.className).not.toMatch(/hover:opacity-/);
});

test("chrome disabled holds a fill; canvas disabled holds opacity", async () => {
  const send = await sendButton({ empty: true });
  expect(send).toBeDisabled();
  expect(send).toHaveClass(...CHROME_DISABLED);
  expect(send.className).not.toMatch(/disabled:opacity-60/);

  const continueBtn = await continueButton();
  expect(continueBtn).toHaveClass(...CHROME_DISABLED);

  const reveal = await revealButton({ disabled: true });
  expect(reveal).toBeDisabled();
  expect(reveal).toHaveClass(CANVAS_DISABLED);

  const accept = await acceptButton();
  expect(accept).toHaveClass(CANVAS_DISABLED);
});

test("busy send pulses and stays disabled", async () => {
  const send = await sendButton({ busy: true });

  expect(send).toBeDisabled();
  expect(send).toHaveClass("animate-pulse");
});

const SRC = join(process.cwd(), "src");

function localFilledPrimaries(): string[] {
  const walk = (directory: string): string[] =>
    readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
      const path = `${directory}/${entry.name}`;
      if (entry.isDirectory()) {
        return walk(path);
      }
      return entry.name.endsWith(".tsx") && !entry.name.endsWith(".test.tsx") ? [path] : [];
    });

  return walk(SRC).flatMap((file) => {
    if (file.endsWith("/components/ui/button.tsx")) {
      return [];
    }
    const text = readFileSync(file, "utf8");
    const relative = file.split("/src/")[1] ?? file;
    const leaks: string[] = [];
    if (text.includes("hover:opacity-90")) {
      leaks.push(`${relative}: hover:opacity-90`);
    }
    if (
      /\b(?:bg-fg|bg-brand)\b[\s\S]{0,120}\btext-bg-deep\b/.test(text) ||
      /\btext-bg-deep\b[\s\S]{0,120}\b(?:bg-fg|bg-brand)\b/.test(text)
    ) {
      leaks.push(`${relative}: local filled primary`);
    }
    return leaks;
  });
}

async function continueButton(): Promise<HTMLElement> {
  server.use(http.get("/topics/topic-1", () => HttpResponse.json(dashboard())));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <TopicPage topicId="topic-1" />
    </QueryClientProvider>,
  );
  return screen.findByRole("button", { name: "Continue: Application" });
}

async function acceptButton(): Promise<HTMLElement> {
  render(<PlanBlock block={planBlock} onAcceptPlan={() => Promise.resolve()} />);
  return screen.getByRole("button", { name: "Accept plan" });
}

async function revealButton(options: { disabled?: boolean } = {}): Promise<HTMLElement> {
  render(
    <PredictRevealBlock
      block={predictionBlock}
      onSubmitInteraction={options.disabled ? undefined : () => Promise.resolve()}
    />,
  );
  return screen.getByRole("button", { name: "Reveal answer" });
}

async function sendButton(options: { empty?: boolean; busy?: boolean } = {}): Promise<HTMLElement> {
  render(
    <Composer
      busy={options.busy === true}
      canSubmitEmpty={options.busy === true}
      onSubmit={() => undefined}
      placeholder="Ask a question"
    />,
  );
  const send = screen.getByRole("button", { name: "Send message" });
  if (options.empty !== true && options.busy !== true) {
    fireEvent.change(screen.getByRole("textbox", { name: "Ask a question" }), {
      target: { value: "hello" },
    });
  }
  return send;
}

const predictionBlock: CanvasBlock = {
  id: "predict-1",
  position: 1,
  type: "predict_reveal",
  revision: 1,
  status: "active",
  semantic_label: "Predict release",
  payload: { question: "What happens next?", answer: "The lock releases." },
  source_refs: [],
  degraded_from: null,
};

const planBlock: CanvasBlock = {
  id: "plan-1",
  position: 2,
  type: "plan",
  revision: 1,
  status: "active",
  semantic_label: "Learning plan",
  payload: {
    title: "Locks, end to end",
    status: "validated",
    plan_id: "plan-9",
    version: 1,
    items: [],
  },
  source_refs: [],
  degraded_from: null,
};

function dashboard(): TopicDashboard {
  return {
    id: "topic-1",
    name: "Databases",
    goal: "Understand transactions",
    accepted_plan: {
      id: "plan-1",
      version: 1,
      title: "Transaction foundations",
      overview: "Build foundations before applying them.",
      items: [
        {
          id: "item-1",
          item_key: "foundation",
          title: "Foundation",
          objective: "Explain transaction boundaries.",
          prerequisites: [],
          page_ranges: [],
          state: "covered",
          study_id: "study-1",
          has_canvas: true,
        },
        {
          id: "item-2",
          item_key: "application",
          title: "Application",
          objective: "Apply transaction boundaries safely.",
          prerequisites: ["foundation"],
          page_ranges: [],
          state: "not_started",
          study_id: null,
          has_canvas: false,
        },
      ],
    },
    next_plan_item_id: "item-2",
    studies: [],
  };
}
