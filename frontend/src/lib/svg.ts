import DOMPurify from "dompurify";

// Defense in depth (§5.4): the server allowlist pipeline is the primary gate; this strict SVG-profile
// pass runs again in the browser before any dangerouslySetInnerHTML injection.
export function sanitizeIllustrationSvg(svg: string): string {
  return DOMPurify.sanitize(svg, {
    USE_PROFILES: { svg: true },
    FORBID_TAGS: ["script", "foreignObject", "style", "use", "a", "image"],
    FORBID_ATTR: ["style", "href", "xlink:href"],
  });
}

// The Illustrator lays its drawing out in raw user units against a pixel formula the prompt gives it
// (box width = max(title_chars x 8, subtitle_chars x 7) + 24), so one user unit is one CSS pixel by
// construction and the viewBox is the size the drawing was authored at. Rendering wider than that
// multiplies every authored size -- type included -- by a factor the author cannot see, and the
// sanitizer above strips `style`, so the drawing cannot cap itself from its side.
export function illustrationCeiling(svg: string): number | null {
  const viewBox = /viewBox\s*=\s*"\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+[\d.]+\s*"/.exec(svg);
  if (viewBox === null) {
    return null;
  }
  const width = Number(viewBox[1]);
  return Number.isFinite(width) && width > 0 ? width : null;
}
