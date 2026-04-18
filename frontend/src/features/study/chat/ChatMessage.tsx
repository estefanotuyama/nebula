import ReactMarkdown from "react-markdown"
import { cn } from "@/lib/utils"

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
  const isUser = role === "user"

  return (
    <div className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[85%] rounded-xl px-3.5 py-2.5 text-base leading-relaxed",
          isUser
            ? "bg-primary/15 text-foreground"
            : "bg-surface text-foreground",
        )}
      >
        {isUser ? (
          <p>{content}</p>
        ) : content ? (
          <ReactMarkdown
            components={{
              p: ({ children }) => (
                <p className="mb-2 last:mb-0">{children}</p>
              ),
              h1: ({ children }) => (
                <h3 className="mb-1.5 mt-3 font-semibold first:mt-0">
                  {children}
                </h3>
              ),
              h2: ({ children }) => (
                <h4 className="mb-1.5 mt-3 font-semibold first:mt-0">
                  {children}
                </h4>
              ),
              h3: ({ children }) => (
                <h5 className="mb-1 mt-2.5 font-semibold first:mt-0">
                  {children}
                </h5>
              ),
              strong: ({ children }) => (
                <strong className="font-semibold">{children}</strong>
              ),
              em: ({ children }) => <em className="italic">{children}</em>,
              a: ({ href, children }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-nebula-primary underline underline-offset-2"
                >
                  {children}
                </a>
              ),
              blockquote: ({ children }) => (
                <blockquote className="my-2 border-l-2 border-text-muted/30 pl-3 text-text-muted">
                  {children}
                </blockquote>
              ),
              pre: ({ children }) => (
                <pre className="my-2 overflow-x-auto rounded-lg bg-surface-subtle p-3 text-xs">
                  {children}
                </pre>
              ),
              code: ({ className, children }) => {
                const isBlock = className?.includes("language-")
                if (isBlock) {
                  return <code className={className}>{children}</code>
                }
                return (
                  <code className="rounded bg-surface-subtle px-1 py-0.5 text-xs">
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
              hr: () => <hr className="my-3 border-text-muted/20" />,
            }}
          >
            {content}
          </ReactMarkdown>
        ) : isStreaming ? (
          <div className="flex items-center gap-1 py-1">
            <span className="size-1.5 animate-pulse rounded-full bg-text-muted" />
            <span className="size-1.5 animate-pulse rounded-full bg-text-muted [animation-delay:150ms]" />
            <span className="size-1.5 animate-pulse rounded-full bg-text-muted [animation-delay:300ms]" />
          </div>
        ) : null}
      </div>
    </div>
  )
}
