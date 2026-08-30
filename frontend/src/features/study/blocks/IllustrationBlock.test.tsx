import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import * as svgLib from "@/lib/svg";

import type { CanvasBlock } from "../types";
import { IllustrationBlock } from "./IllustrationBlock";

const activeSvg = (svg: string): CanvasBlock => ({
  id: "illustration-active",
  position: 0,
  type: "illustration",
  revision: 1,
  status: "active",
  semantic_label: "Diffusion",
  payload: {
    title: "Diffusion",
    alt_text: "Particles spreading out",
    description: "A visual metaphor for spreading.",
    svg,
  },
  source_refs: [],
  degraded_from: null,
});

test("routes the authored svg through the DOMPurify wrapper before injecting it", () => {
  const spy = vi.spyOn(svgLib, "sanitizeIllustrationSvg");
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img">' +
    '<title>t</title><rect class="ill-panel" x="0" y="0" width="10" height="10"/></svg>';

  const { container } = render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(spy).toHaveBeenCalledWith(svg);
  expect(container.querySelector("svg")).not.toBeNull();
  expect(screen.getByRole("img", { name: "Particles spreading out" })).toBeInTheDocument();
  spy.mockRestore();
});

test("strips a smuggled script from the injected illustration", () => {
  const hostile =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">' +
    '<script>window.stolen = true</script>' +
    '<rect class="ill-panel" x="0" y="0" width="10" height="10"/></svg>';

  const { container } = render(<IllustrationBlock block={activeSvg(hostile)} />);

  expect(container.querySelector("svg")).not.toBeNull();
  expect(container.querySelector("script")).toBeNull();
});

test("does not size a sanitized illustration above its authored width", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 120">' +
    '<rect class="ill-panel" x="0" y="0" width="220" height="120"/></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(screen.getByRole("img", { name: "Particles spreading out" })).toHaveStyle({
    width: "220px",
  });
});

test("shows a caption alongside the drawing", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img"><title>t</title></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(screen.getByRole("heading", { name: "Diffusion" })).toBeInTheDocument();
  expect(screen.getByText("A visual metaphor for spreading.")).toBeInTheDocument();
});
