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

const technicalSvgs = [
  {
    name: "finite automaton",
    title: "Finite automaton",
    geometry: "circle",
    svg:
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 240" role="img">' +
      "<title>Finite automaton</title><desc>Initial q0 and accepting q1.</desc>" +
      '<circle class="ill-panel ill-stroke" cx="115" cy="120" r="36"/>' +
      '<circle class="ill-panel ill-stroke-a" cx="305" cy="120" r="36"/>' +
      '<circle class="ill-panel ill-stroke-a" cx="305" cy="120" r="29"/>' +
      '<text class="ill-text" x="115" y="126">q0</text>' +
      '<text class="ill-text" x="305" y="126">q1</text></svg>',
  },
  {
    name: "right triangle",
    title: "Right triangle",
    geometry: "polyline",
    svg:
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 240" role="img">' +
      "<title>Right triangle</title><desc>Legs a and b, hypotenuse c, and a right-angle mark.</desc>" +
      '<line class="ill-stroke-a" x1="72" y1="194" x2="72" y2="46"/>' +
      '<line class="ill-stroke-a" x1="72" y1="194" x2="354" y2="194"/>' +
      '<line class="ill-stroke-b" x1="72" y1="46" x2="354" y2="194"/>' +
      '<polyline class="ill-stroke" fill="none" points="72 170 96 170 96 194"/></svg>',
  },
] as const;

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

test.each(technicalSvgs)("renders a conventional $name through the production SVG path", (fixture) => {
  const { container } = render(<IllustrationBlock block={activeSvg(fixture.svg)} />);
  const svg = container.querySelector("svg");

  expect(svg).not.toBeNull();
  expect(svg?.querySelector("title")).toHaveTextContent(fixture.title);
  expect(svg?.querySelector("desc")).not.toBeNull();
  expect(svg?.querySelector(fixture.geometry)).not.toBeNull();
  expect(screen.getByRole("img", { name: "Particles spreading out" })).toHaveStyle({
    width: "440px",
  });
});

test("keeps the figure title and accessible drawing without exposing its generation brief", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img"><title>t</title></svg>';

  render(<IllustrationBlock block={activeSvg(svg)} />);

  expect(screen.getByRole("heading", { name: "Diffusion" })).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Particles spreading out" })).toBeInTheDocument();
  expect(screen.queryByText("A visual metaphor for spreading.")).toBeNull();
});

test("keeps the old named drawing visible while an update is pending", () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect class="ill-panel" width="10" height="10"/></svg>';

  render(
    <IllustrationBlock
      block={{ ...activeSvg(svg), revision: 2, status: "pending" }}
    />,
  );

  expect(
    screen.getByRole("img", { name: "Particles spreading out" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Diffusion" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent(
    "Updating illustration…",
  );
  expect(screen.getByRole("status").closest('[aria-busy="true"]')).toBeNull();
});

test("describes a pending technical or metaphorical drawing generically", () => {
  render(<IllustrationBlock block={{ ...activeSvg(""), status: "pending" }} />);

  expect(screen.getByRole("status")).toHaveTextContent("Preparing an illustration…");
});
