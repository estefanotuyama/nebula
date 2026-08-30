// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const css = readFileSync(fileURLToPath(new URL("./globals.css", import.meta.url)), "utf8");

const SURFACE_TOKENS = ["bg-deep", "bg", "bg-elev", "surface", "surface-2", "surface-3"];

test("--fg-faint clears WCAG AA on every surface in the ramp", () => {
  const text = translucentToken("fg-faint");

  const belowAa = SURFACE_TOKENS.filter((token) => {
    const surface = solidToken(token);
    return contrast(composite(text, surface), surface) < 4.5;
  });

  expect(belowAa).toEqual([]);
});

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
  const surface = solidToken("bg-elev");
  const below = [...css.matchAll(/^\.(ill-fill-[a-z0-9-]+)\s*\{\s*fill:\s*var\(--([a-z0-9-]+)\)/gm)]
    .filter((match) => !match[1].includes("soft"))
    .filter((match) => contrast(paint(match[2], surface), surface) < 3)
    .map((match) => `.${match[1]} (${match[2]})`);

  expect(below).toEqual([]);
});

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

test("a button says it is a button under the pointer", () => {
  expect(css).toMatch(/button:not\(:disabled\)[^{]*\{[^}]*cursor:\s*pointer/);
});

test("focus is drawn by one rule, and that rule sets a style and a width", () => {
  const focusRule = /:focus-visible\s*\{([^}]*)\}/.exec(css)?.[1] ?? "";

  expect(focusRule).toMatch(/outline:\s*1px\s+solid\s+var\(--color-ring\)/);
});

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
