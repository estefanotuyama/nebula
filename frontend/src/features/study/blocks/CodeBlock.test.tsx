import { render, screen } from "@testing-library/react";
import { codeToHtml } from "shiki";
import { beforeEach, vi } from "vitest";

import type { CanvasBlock } from "../types";
import { CodeBlock } from "./CodeBlock";

vi.mock("shiki", () => ({ codeToHtml: vi.fn() }));

const mockCodeToHtml = vi.mocked(codeToHtml);

beforeEach(() => {
  mockCodeToHtml.mockReset();
  mockCodeToHtml.mockImplementation(() => new Promise<string>(() => undefined));
});

function codeBlock(code: string, language = "python"): CanvasBlock {
  return {
    id: "code-1",
    position: 0,
    type: "code",
    revision: 1,
    status: "active",
    semantic_label: "Code",
    payload: { language, code, title: "Example", explanation: "Named parameters stay in order." },
    source_refs: [],
    degraded_from: null,
  };
}

test("keeps the title, language, code, and explanation", () => {
  render(<CodeBlock block={codeBlock("print(1)")} />);

  expect(screen.getByText("Example")).toBeInTheDocument();
  expect(screen.getByText("python")).toBeInTheDocument();
  expect(screen.getByText("print(1)")).toBeInTheDocument();
  expect(screen.getByText("Named parameters stay in order.")).toBeInTheDocument();
});

test("renders the highlighter result for the authored code and language", async () => {
  const code = "const answer = 42;";
  mockCodeToHtml.mockResolvedValueOnce("<span>Highlighted code</span>");
  render(<CodeBlock block={codeBlock(code, "typescript")} />);

  expect(mockCodeToHtml).toHaveBeenCalledWith(
    code,
    expect.objectContaining({ lang: "typescript" }),
  );
  expect(await screen.findByText("Highlighted code")).toBeInTheDocument();
});
