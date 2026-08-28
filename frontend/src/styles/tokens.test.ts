// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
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

// WCAG 1.4.11 holds a graphic that carries meaning to 3:1, the way 1.4.3 holds the 11-12px text above
// to 4.5:1. The edge ramp cannot reach it at any step -- 0.15 white tops out at 1.62:1 -- because it
// exists for boundaries that carry no meaning of their own. Marks are painted from the fg ramp instead.
const MARK_TOKENS = ["fg-faint", "fg-muted"];

test("the fg ramp that paints non-text marks clears WCAG 1.4.11 on every surface", () => {
  const belowAa = MARK_TOKENS.flatMap((name) => {
    const mark = translucentToken(name);
    return SURFACE_TOKENS.filter((token) => {
      const surface = solidToken(token);
      return contrast(composite(mark, surface), surface) < 3;
    }).map((token) => `--${name} on --${token}`);
  });

  expect(belowAa).toEqual([]);
});

test("illustration mark fills clear WCAG 1.4.11 on the panel they are drawn on", () => {
  // IllustrationBlock paints the figure on bg-elev. Soft fills (~0.08 / ~0.14) are washes, not marks;
  // .ill-fill-a and .ill-fill-b are the marks, and they have to stay readable on that panel.
  const surface = solidToken("bg-elev");
  const below = [...css.matchAll(/^\.(ill-fill-[a-z0-9-]+)\s*\{\s*fill:\s*var\(--([a-z0-9-]+)\)/gm)]
    .filter((match) => !match[1].includes("soft"))
    .filter((match) => contrast(paint(match[2], surface), surface) < 3)
    .map((match) => `.${match[1]} (${match[2]})`);

  expect(below).toEqual([]);
});

// A stroke or a fill *is* the graphic, so it can never be one of the boundaries the edge ramp is for.
// This is the check the 1.4.3 pass above never had: a not-started plan glyph and every neutral line in
// an agent-drawn illustration were painted at 1.44-1.57:1 while their siblings sat at 7:1 and 16.7:1.
test("no stroke or fill is painted from the edge ramp", () => {
  const cssMarks = [...css.matchAll(/[{;]\s*(fill|stroke):\s*var\(--(edge[a-z-]*)\)/g)].map(
    (match) => `globals.css: ${match[1]}: var(--${match[2]})`,
  );
  const utilityMarks = sourceFiles().flatMap((file) =>
    [...readFileSync(file, "utf8").matchAll(/\b(?:fill|stroke)-edge[a-z-]*/g)].map(
      (match) => `${file.split("/src/")[1]}: ${match[0]}`,
    ),
  );

  expect([...cssMarks, ...utilityMarks]).toEqual([]);
});

// Tailwind v4's Preflight sets `button { cursor: default }`, and the app overrode it in exactly one
// place -- a <label> in QuizBlock. Measured at 1440x900: "Open sidebar", "Grounded in 1 source",
// "Attach a source" and the coverage caption all resolved to `default`. The design leans on borderless
// text-buttons, so for several of them the pointer is the whole affordance.
test("a button says it is a button under the pointer", () => {
  expect(css).toMatch(/button:not\(:disabled\)[^{]*\{[^}]*cursor:\s*pointer/);
});

// Thirteen controls carried the 1px --color-ring themselves and every other focusable element fell
// through to the browser, because `outline-ring/50` on `*` sets the outline's *colour* and never its
// style or width. Measured at 1440x900 with a real Tab: the canvas gutter button and a library row
// both came back `outline: <ring/50> auto 1px` with `box-shadow: none`, against `outline: none` plus
// `box-shadow: rgb(246, 247, 249) 0 0 0 1px` on the designed ones -- two focus languages, and the
// undesigned one covered the primary navigation surface and every block on the canvas.
test("focus is drawn by one rule, and that rule sets a style and a width", () => {
  const focusRule = /:focus-visible\s*\{([^}]*)\}/.exec(css)?.[1] ?? "";

  expect(focusRule).toMatch(/outline:\s*1px\s+solid\s+var\(--color-ring\)/);
});

// The token file declared a 56/44/32/22/18 type scale, four letter-spacings and four line-heights
// that nothing outside this file referenced: the app's real scale is Tailwind's own, so a
// contributor reaching for --t-h2 got a number the product does not use. Either wire it or delete it.
test("every type token globals.css declares is one the app uses", () => {
  const declared = [...css.matchAll(/^\s*(--(?:t|ls|lh)-[a-z0-9-]+):/gm)].map((match) => match[1]);
  const sources = sourceFiles()
    .map((file) => readFileSync(file, "utf8"))
    .join("\n");

  const unused = declared.filter(
    (token) => !css.includes(`var(${token})`) && !sources.includes(token),
  );

  expect(unused).toEqual([]);
});

// A teaching tool has to show code the learner can retype. JetBrains Mono ships programming
// ligatures on by default, so `->` rendered as a single arrow glyph and `!=` as a struck equals --
// verified on the seeded catalog study, whose code block printed "observe → predict → check".
test("code renders the characters it says, not their ligatures", () => {
  expect(css).toMatch(/font-variant-ligatures:\s*none/);
});

function sourceFiles(): string[] {
  const root = fileURLToPath(new URL("..", import.meta.url));
  const walk = (directory: string): string[] =>
    readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
      const path = `${directory}/${entry.name}`;
      if (entry.isDirectory()) {
        return walk(path);
      }
      return entry.name.endsWith(".tsx") && !entry.name.endsWith(".test.tsx") ? [path] : [];
    });
  return walk(root);
}

type Rgb = [number, number, number];
type Translucent = { rgb: Rgb; alpha: number };

function paint(name: string, surface: Rgb): Rgb {
  try {
    return solidToken(name);
  } catch {
    return composite(translucentToken(name), surface);
  }
}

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
