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
