import { Eyebrow } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"
import { useHighlightedCode } from "./useHighlightedCode"

interface CodeBlockProps {
  block: {
    type: "code"
    language: string
    code: string
    title: string | null
    explanation: string | null
    source_slides: number[]
  }
}

export function CodeBlock({ block }: CodeBlockProps) {
  const highlightedHtml = useHighlightedCode(block.code, block.language)

  return (
    <div className="group my-5">
      <StudyAccentCard accent={getBlockAccent("code")} padding={0}>
        <div
          className="flex items-center gap-3 px-4 py-2"
          style={{
            borderBottom: "1px solid var(--edge-faint)",
          }}
        >
          {block.title && (
            <span
              className="mono text-fg-secondary"
              style={{ fontSize: 11.5, letterSpacing: "0.03em" }}
            >
              {block.title}
            </span>
          )}
          <span className="ml-auto">
            <Eyebrow as="span" className="study-accent-label">
              {block.language}
            </Eyebrow>
          </span>
        </div>
        {highlightedHtml ? (
          <div
            className="overflow-x-auto p-[14px_16px] [&_pre]:m-0 [&_pre]:bg-transparent [&_code]:text-[12.5px] [&_code]:leading-[1.7]"
            dangerouslySetInnerHTML={{ __html: highlightedHtml }}
          />
        ) : (
          <pre className="m-0 overflow-x-auto whitespace-pre p-[14px_16px]">
            <code
              className="mono text-fg"
              style={{ fontSize: 12.5, lineHeight: 1.7, opacity: 0.9 }}
            >
              {block.code}
            </code>
          </pre>
        )}
      </StudyAccentCard>
      {block.explanation && (
        <p
          className="serif mt-2 italic text-fg-muted"
          style={{ fontSize: 14, lineHeight: 1.6 }}
        >
          {block.explanation}
        </p>
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
