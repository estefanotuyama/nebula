import DOMPurify from "dompurify";

// Sanitize again in the browser before injecting server-filtered SVG.
export function sanitizeIllustrationSvg(svg: string): string {
  return DOMPurify.sanitize(svg, {
    USE_PROFILES: { svg: true },
    FORBID_TAGS: ["script", "foreignObject", "style", "use", "a", "image"],
    FORBID_ATTR: ["style", "href", "xlink:href"],
  });
}

// One authored SVG user unit maps to one CSS pixel; never scale a drawing above its viewBox size.
export function illustrationSize(svg: string): { width: number; height: number } | null {
  const viewBox = /viewBox\s*=\s*"\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"/.exec(svg);
  if (viewBox === null) {
    return null;
  }
  const width = Number(viewBox[1]);
  const height = Number(viewBox[2]);
  return width > 0 && height > 0 ? { width, height } : null;
}
