// @vitest-environment node
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const css = readFileSync(fileURLToPath(new URL("./globals.css", import.meta.url)), "utf8");

// --fg-faint labels sections and captions at 11-12px, which WCAG 1.4.3 treats as normal text and
// holds to 4.5:1. It is used on more than one surface step, so the whole ramp is the test.
const SURFACE_TOKENS = ["bg-deep", "bg", "bg-elev", "surface", "surface-2", "surface-3"];

test("--fg-faint clears WCAG AA on every surface in the ramp", () => {
  const text = translucentToken("fg-faint");

  const belowAa = SURFACE_TOKENS.filter((token) => {
    const surface = solidToken(token);
    return contrast(composite(text, surface), surface) < 4.5;
  });

  expect(belowAa).toEqual([]);
});

type Rgb = [number, number, number];
type Translucent = { rgb: Rgb; alpha: number };

function solidToken(name: string): Rgb {
  const match = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`).exec(css);
  if (match === null) {
    throw new Error(`--${name} is not a hex token`);
  }
  const hex = match[1].slice(1);
  return [0, 2, 4].map((offset) => Number.parseInt(hex.slice(offset, offset + 2), 16)) as Rgb;
}

function translucentToken(name: string): Translucent {
  const match = new RegExp(
    `--${name}:\\s*rgba\\(\\s*(\\d+),\\s*(\\d+),\\s*(\\d+),\\s*([\\d.]+)\\s*\\)`,
  ).exec(css);
  if (match === null) {
    throw new Error(`--${name} is not an rgba token`);
  }
  return {
    rgb: [Number(match[1]), Number(match[2]), Number(match[3])] as Rgb,
    alpha: Number(match[4]),
  };
}

function composite(text: Translucent, surface: Rgb): Rgb {
  return text.rgb.map(
    (channel, index) => channel * text.alpha + surface[index] * (1 - text.alpha),
  ) as Rgb;
}

function contrast(first: Rgb, second: Rgb): number {
  const [light, dark] = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

function luminance([red, green, blue]: Rgb): number {
  const [r, g, b] = [red, green, blue].map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
