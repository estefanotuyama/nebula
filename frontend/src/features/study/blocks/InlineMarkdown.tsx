import ReactMarkdown from "react-markdown"

interface InlineMarkdownProps {
  children: string
}

export function InlineMarkdown({ children }: InlineMarkdownProps) {
  return <ReactMarkdown>{children}</ReactMarkdown>
}