import katex from "katex";
import "katex/dist/katex.min.css";
import ReactMarkdown, { type Components, type ExtraProps, type Options } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

import { cn } from "@/lib/utils";

const INLINE_ELEMENTS = ["p", "strong", "em", "del", "code", "a", "br"];
const PHRASE_ELEMENTS = INLINE_ELEMENTS.filter((element) => element !== "p");
const PROSE_ELEMENTS = [
  ...INLINE_ELEMENTS,
  "ol",
  "ul",
  "li",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
];
const REMARK_PLUGINS: Options["remarkPlugins"] = [remarkGfm, [remarkMath, { singleDollarTextMath: false }]];
// Model-authored markdown must not initiate remote image requests.
const REMOTE_ELEMENTS = ["img"];
const CELL = "border border-edge-faint px-2 py-1 align-top";
const HEADING = "font-medium text-fg";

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
  code: ({ children, className }) => {
    const math = className?.split(" ").find((name) => name.startsWith("math-"));
    if (math !== undefined) {
      return <MathMarkup display={math === "math-display"} latex={String(children)} />;
    }
    return (
      <code className="rounded bg-surface-2 px-1 py-0.5 font-mono text-[0.9em] text-fg [pre_&]:bg-transparent [pre_&]:p-0">
        {children}
      </code>
    );
  },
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
  pre: ({ children, node }) =>
    node?.children[0]?.type === "element" &&
    String(node.children[0].properties.className).includes("math-display") ? (
      children
    ) : (
      <pre className="overflow-x-auto rounded-lg border border-edge bg-bg-deep p-3 text-sm leading-relaxed text-fg">
        {children}
      </pre>
    ),
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  td: ({ children }) => <td className={CELL}>{children}</td>,
  th: ({ children }) => <th className={`${CELL} text-left font-medium text-fg`}>{children}</th>,
  ul: ({ children }) => <ul className="list-disc space-y-1 pl-5">{children}</ul>,
};

// KaTeX escapes its output, and trust stays off so \href and \html* cannot emit links or markup.
function MathMarkup({ display, latex }: { display: boolean; latex: string }) {
  const html = katex.renderToString(latex, { displayMode: display, strict: false, throwOnError: false });
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

// ponytail: also rewrites \( and \[ inside code; move to a micromark extension if that bites.
function normalizeMath(markdown: string): string {
  return markdown
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, latex: string) => `\n$$\n${latex.trim()}\n$$\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, latex: string) => `$$${latex}$$`);
}

type HastElement = NonNullable<ExtraProps["node"]>;
type HastContent = HastElement["children"][number];

// Each prose word becomes its own span so React mounts, and fades in, only newly streamed words.
// Code and math (rendered from code elements) keep their raw text.
function rehypeStreamWords() {
  const wrap = (parent: { children: HastContent[] }) => {
    parent.children = parent.children.flatMap((child): HastContent[] => {
      if (child.type === "element") {
        if (child.tagName !== "code" && child.tagName !== "pre") {
          wrap(child);
        }
        return [child];
      }
      if (child.type !== "text" || child.value.trim() === "") {
        return [child];
      }
      return child.value
        .split(/(\s+)/)
        .filter((part) => part !== "")
        .map((part) =>
          /^\s/.test(part)
            ? { type: "text", value: part }
            : {
                type: "element",
                tagName: "span",
                properties: { className: ["stream-word"] },
                children: [{ type: "text", value: part }],
              },
        );
    });
  };
  return wrap;
}
const STREAM_PLUGINS: Options["rehypePlugins"] = [rehypeStreamWords];

type InlineMarkdownProps = {
  children: string;
  className?: string;
};

export function InlineMarkdown({ children, className }: InlineMarkdownProps) {
  return (
    <div className={cn("space-y-3 wrap-anywhere", className)}>
      <ReactMarkdown
        allowedElements={PROSE_ELEMENTS}
        components={CHAT_COMPONENTS}
        remarkPlugins={REMARK_PLUGINS}
        unwrapDisallowed
      >
        {normalizeMath(children)}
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
      {normalizeMath(children)}
    </ReactMarkdown>
  );
}

export function ChatMarkdown({ children, streaming = false }: { children: string; streaming?: boolean }) {
  return (
    <div className="space-y-3 wrap-anywhere">
      <ReactMarkdown
        components={CHAT_COMPONENTS}
        disallowedElements={REMOTE_ELEMENTS}
        rehypePlugins={streaming ? STREAM_PLUGINS : undefined}
        remarkPlugins={REMARK_PLUGINS}
        unwrapDisallowed
      >
        {normalizeMath(children)}
      </ReactMarkdown>
    </div>
  );
}
