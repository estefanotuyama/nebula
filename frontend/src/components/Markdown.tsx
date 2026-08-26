import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

// Canvas text is inline-only: the block catalog already owns every block-level construct
// (## → heading, - → key_points, ``` → code, | → table, > → callout), so rendering one inside
// a text block would give that block type a competitor. unwrapDisallowed keeps the words.
const INLINE_ELEMENTS = ["p", "strong", "em", "del", "code", "a", "br"];
// The same vocabulary without the paragraph, so the output is phrasing content only and drops in
// wherever a renderer used to print a raw string -- a heading, a table cell, a list item, a labelled
// run inside an existing <p> -- without disturbing that element's layout. The compose brief tells
// the Composer inline emphasis is fine in every block's text, so every prose field needs one of
// these two surfaces or the learner reads the asterisks.
const PHRASE_ELEMENTS = INLINE_ELEMENTS.filter((element) => element !== "p");
const REMARK_PLUGINS = [remarkGfm];
// img is the only markdown element that fetches a remote resource, and chat text is model-authored
// over user-uploaded sources -- the same injection channel the SVG sanitizer rejects href/xlink:href
// for. ImageBlock owns real imagery; there is no CSP behind this to catch a beacon URL.
const REMOTE_ELEMENTS = ["img"];
const CELL = "border border-edge-faint px-2 py-1 align-top";
const HEADING = "font-medium text-fg";

// Components take only the props they forward: markdown here is model-authored, so nothing
// else reaches the DOM.
const INLINE_COMPONENTS: Components = {
  a: ({ children, href }) => (
    <a
      className="underline underline-offset-2 hover:text-fg"
      href={href}
      rel="noopener noreferrer"
      target="_blank"
    >
      {children}
    </a>
  ),
  code: ({ children }) => (
    <code className="rounded bg-surface-2 px-1 py-0.5 font-mono text-[0.9em] text-fg [pre_&]:bg-transparent [pre_&]:p-0">
      {children}
    </code>
  ),
};

const CHAT_COMPONENTS: Components = {
  ...INLINE_COMPONENTS,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-edge pl-3 text-fg-muted">{children}</blockquote>
  ),
  h1: ({ children }) => <h1 className={HEADING}>{children}</h1>,
  h2: ({ children }) => <h2 className={HEADING}>{children}</h2>,
  h3: ({ children }) => <h3 className={HEADING}>{children}</h3>,
  hr: () => <hr className="border-t border-edge-faint" />,
  ol: ({ children, start }) => (
    <ol className="list-decimal space-y-1 pl-5" start={start}>
      {children}
    </ol>
  ),
  p: ({ children }) => <p className="whitespace-pre-wrap leading-relaxed">{children}</p>,
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-lg border border-edge bg-bg-deep p-3 text-sm leading-relaxed text-fg">
      {children}
    </pre>
  ),
  // The chat rail is a percentage-width flex child under an overflow-hidden parent: content wider
  // than the rail is clipped, never scrolled, unless it carries its own scroll box.
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  td: ({ children }) => <td className={CELL}>{children}</td>,
  th: ({ children }) => <th className={`${CELL} text-left font-medium text-fg`}>{children}</th>,
  ul: ({ children }) => <ul className="list-disc space-y-1 pl-5">{children}</ul>,
};

type InlineMarkdownProps = {
  children: string;
  className?: string;
};

export function InlineMarkdown({ children, className }: InlineMarkdownProps) {
  return (
    <div className={cn("space-y-3 wrap-anywhere", className)}>
      <ReactMarkdown
        allowedElements={INLINE_ELEMENTS}
        components={INLINE_COMPONENTS}
        remarkPlugins={REMARK_PLUGINS}
        unwrapDisallowed
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

export function PhraseMarkdown({ children }: { children: string | undefined }) {
  if (children === undefined || children === "") {
    return null;
  }
  return (
    <ReactMarkdown
      allowedElements={PHRASE_ELEMENTS}
      components={INLINE_COMPONENTS}
      remarkPlugins={REMARK_PLUGINS}
      unwrapDisallowed
    >
      {children}
    </ReactMarkdown>
  );
}

export function ChatMarkdown({ children }: { children: string }) {
  return (
    <div className="space-y-3 wrap-anywhere">
      <ReactMarkdown
        components={CHAT_COMPONENTS}
        disallowedElements={REMOTE_ELEMENTS}
        remarkPlugins={REMARK_PLUGINS}
        unwrapDisallowed
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
