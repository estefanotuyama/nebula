import { Eyebrow, NebCard } from "@/components/atmosphere"
import { getBlockAccent } from "@/features/study/lib/cardAccents"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentScope } from "./StudyAccent"

interface ImageRefBlockProps {
  block: {
    type: "image_ref"
    slide_number: number
    image_index: number
    alt_text: string
    explanation: string
    image_url?: string
    source_slides: number[]
  }
}

export function ImageRefBlock({ block }: ImageRefBlockProps) {
  return (
    <div className="group my-5">
      <NebCard padding={0}>
        {block.image_url ? (
          <img
            src={block.image_url}
            alt={block.alt_text}
            className="max-h-[500px] w-full object-contain"
            style={{
              borderTopLeftRadius: 14,
              borderTopRightRadius: 14,
            }}
          />
        ) : (
          <div
            className="flex h-40 items-center justify-center text-fg-faint"
            style={{
              background: "var(--bg-elev)",
              borderTopLeftRadius: 14,
              borderTopRightRadius: 14,
            }}
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <path d="m21 15-5-5L5 21" />
            </svg>
          </div>
        )}
        <StudyAccentScope
          accent={getBlockAccent("image_ref")}
          className="study-accent-caption px-[20px] py-[18px]"
          style={{
            borderTop: "1px solid var(--edge-faint)",
          }}
        >
          <Eyebrow as="span" className="study-accent-label">
            Figure
          </Eyebrow>
          <p
            className="serif mt-1.5 text-fg"
            style={{ fontSize: 15, fontWeight: 500, lineHeight: 1.4 }}
          >
            {block.alt_text}
          </p>
          <p
            className="serif mt-1 italic text-fg-secondary"
            style={{ fontSize: 14, lineHeight: 1.6 }}
          >
            {block.explanation}
          </p>
        </StudyAccentScope>
      </NebCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
