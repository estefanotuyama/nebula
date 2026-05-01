import ReactMarkdown from "react-markdown"

interface InlineMarkdownProps {
  children: string
}

export function InlineMarkdown({ children }: InlineMarkdownProps) {
  return (
    <ReactMarkdown
      components={{
        p: ({ children }) => <>{children}</>,
        em: ({ children }) => (
          <em className="serif italic text-fg-secondary">{children}</em>
        ),
        strong: ({ children }) => (
          <strong className="text-fg" style={{ fontWeight: 550 }}>
            {children}
          </strong>
        ),
        code: ({ children }) => (
          <code
            className="mono text-fg"
            style={{
              background: "rgba(244, 245, 251, 0.06)",
              padding: "1px 6px",
              borderRadius: 4,
              fontSize: 13,
            }}
          >
            {children}
          </code>
        ),
      }}
    >
      {children}
    </ReactMarkdown>
  )
}
