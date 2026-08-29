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

test("shows a caption alongside the drawing", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img"><title>t</title></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(screen.getByRole("heading", { name: "Diffusion" })).toBeInTheDocument();
  expect(screen.getByText("A visual metaphor for spreading.")).toBeInTheDocument();
});

test("an illustration is never blown up past the size it was drawn at", () => {
  // Measured before this: a 220x120 viewBox stretched to 470x256 (2.14x), which took a label authored
  // at 16 units to a 40px box on screen -- larger than the lesson's own 36px h1.
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 120" role="img">' +
    '<title>t</title><text class="ill-text" x="10" y="20" font-size="16">Lowest point</text></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(screen.getByRole("img", { name: "Particles spreading out" })).toHaveStyle({
    width: "220px",
  });
  expect(screen.getByRole("img", { name: "Particles spreading out" })).toHaveClass(
    "canvas-visual-breakout-intrinsic",
  );
});

test("an illustration wider than the figure still shrinks to fit", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 400" role="img"><title>t</title></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  const panel = screen.getByRole("img", { name: "Particles spreading out" });
  expect(panel).toHaveStyle({ width: "900px" });
  expect(panel).toHaveClass("canvas-visual-breakout-intrinsic");
});
