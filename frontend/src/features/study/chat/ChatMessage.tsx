import ReactMarkdown from "react-markdown"
import { Eyebrow } from "@/components/atmosphere"

interface ChatMessageProps {
  role: "user" | "assistant"
  content: string
  isStreaming?: boolean
}

export function ChatMessageBubble({
  role,
  content,
  isStreaming,
}: ChatMessageProps) {
  if (role === "user") {
    return (
      <div className="flex justify-end">
        <div
          className="max-w-[85%] text-fg"
          style={{
            background: "rgba(244, 245, 251, 0.06)",
            borderRadius: "12px 12px 2px 12px",
            padding: "9px 12px",
            fontFamily: "var(--font-ui)",
            fontSize: 13.5,
            lineHeight: 1.55,
          }}
        >
          {content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-1.5">
      <Eyebrow>Tutor</Eyebrow>
      <div
        className="serif text-fg-secondary"
        style={{ fontSize: 13.5, lineHeight: 1.6 }}
      >
        {content ? (
          <ReactMarkdown
            components={{
              p: ({ children }) => (
                <p className="mb-2 last:mb-0">{children}</p>
              ),
              h1: ({ children }) => (
                <h3 className="serif mb-1.5 mt-3 text-fg first:mt-0" style={{ fontSize: 16, fontWeight: 500 }}>
                  {children}
                </h3>
              ),
              h2: ({ children }) => (
                <h4 className="serif mb-1.5 mt-3 text-fg first:mt-0" style={{ fontSize: 15, fontWeight: 500 }}>
                  {children}
                </h4>
              ),
              h3: ({ children }) => (
                <h5 className="serif mb-1 mt-2.5 text-fg first:mt-0" style={{ fontSize: 14, fontWeight: 500 }}>
                  {children}
                </h5>
              ),
              strong: ({ children }) => (
                <strong className="text-fg" style={{ fontWeight: 550 }}>
                  {children}
                </strong>
              ),
              em: ({ children }) => (
                <em className="serif italic text-fg-secondary">{children}</em>
              ),
              a: ({ href, children }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-fg underline underline-offset-2"
                >
                  {children}
                </a>
              ),
              blockquote: ({ children }) => (
                <blockquote
                  className="my-2 pl-3 text-fg-muted"
                  style={{
                    borderLeft: "1px solid rgba(244, 245, 251, 0.1)",
                  }}
                >
                  {children}
                </blockquote>
              ),
              pre: ({ children }) => (
                <pre
                  className="mono my-2 overflow-x-auto rounded-md p-3 text-fg"
                  style={{
                    background: "rgba(244, 245, 251, 0.04)",
                    fontSize: 12,
                  }}
                >
                  {children}
                </pre>
              ),
              code: ({ className, children }) => {
                const isBlock = className?.includes("language-")
                if (isBlock) {
                  return <code className={className}>{children}</code>
                }
                return (
                  <code
                    className="mono text-fg"
                    style={{
                      background: "rgba(244, 245, 251, 0.06)",
                      padding: "1px 6px",
                      borderRadius: 4,
                      fontSize: 12,
                    }}
                  >
                    {children}
                  </code>
                )
              },
              ul: ({ children }) => (
                <ul className="mb-2 list-disc pl-4 last:mb-0">{children}</ul>
              ),
              ol: ({ children }) => (
                <ol className="mb-2 list-decimal pl-4 last:mb-0">{children}</ol>
              ),
              li: ({ children }) => <li className="mb-0.5">{children}</li>,
              hr: () => (
                <hr
                  className="my-3"
                  style={{ borderColor: "rgba(244, 245, 251, 0.08)" }}
                />
              ),
            }}
          >
            {content}
          </ReactMarkdown>
        ) : isStreaming ? (
          <div className="flex items-center gap-1 py-1">
            <span className="size-1.5 animate-pulse rounded-full bg-fg-muted" />
            <span className="size-1.5 animate-pulse rounded-full bg-fg-muted [animation-delay:150ms]" />
            <span className="size-1.5 animate-pulse rounded-full bg-fg-muted [animation-delay:300ms]" />
          </div>
        ) : null}
      </div>
    </div>
  )
}
