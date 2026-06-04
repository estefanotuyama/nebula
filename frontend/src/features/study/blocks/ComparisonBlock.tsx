import { motion } from "framer-motion"
import { Eyebrow, NebCard } from "@/components/atmosphere"
import { getComparisonAccent } from "@/features/study/lib/cardAccents"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerItemVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"
import { StudyAccentCard } from "./StudyAccent"

interface ComparisonBlockProps {
  block: {
    type: "comparison"
    title: string | null
    layout: "table" | "cards"
    columns: {
      label: string
      color: string | null
      items: { dimension: string; value: string }[]
    }[]
    source_slides: number[]
  }
}

function CardsLayout({
  columns,
  isInView,
}: {
  columns: ComparisonBlockProps["block"]["columns"]
  isInView: boolean
}) {
  return (
    <motion.div
      className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3"
      initial="hidden"
      animate={isInView ? "visible" : "hidden"}
      variants={{
        hidden: { opacity: 0 },
        visible: {
          opacity: 1,
          transition: { staggerChildren: 0.08, duration: 0.2 },
        },
      }}
    >
      {columns.map((col, idx) => (
        <motion.div key={idx} variants={staggerItemVariants}>
          <StudyAccentCard accent={getComparisonAccent(idx)} padding="20px 22px">
            <Eyebrow className="study-accent-label">{col.label}</Eyebrow>
            <div className="mt-3 flex flex-col gap-3">
              {col.items.map((item, itemIdx) => (
                <div key={itemIdx}>
                  <p
                    className="mono m-0 text-fg-faint uppercase"
                    style={{ fontSize: 10.5, letterSpacing: "0.1em" }}
                  >
                    {item.dimension}
                  </p>
                  <p
                    className="mt-1 break-words text-fg-secondary"
                    style={{ fontSize: 13.5, lineHeight: 1.5 }}
                  >
                    {item.value}
                  </p>
                </div>
              ))}
            </div>
          </StudyAccentCard>
        </motion.div>
      ))}
    </motion.div>
  )
}

function TableLayout({
  columns,
}: {
  columns: ComparisonBlockProps["block"]["columns"]
}) {
  const maxItems = Math.max(...columns.map((col) => col.items.length))

  return (
    <NebCard padding={0}>
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            <th
              className="p-3 text-left"
              style={{
                borderBottom: "1px solid var(--edge)",
              }}
            />
            {columns.map((col, idx) => (
              <th
                key={idx}
                className="serif break-words p-3 text-center text-fg"
                style={{
                  fontSize: 14,
                  fontWeight: 500,
                  borderBottom: "1px solid var(--edge)",
                }}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: maxItems }, (_, itemIdx) => (
            <tr
              key={itemIdx}
              style={{
                borderTop:
                  itemIdx === 0
                    ? undefined
                    : "1px solid var(--edge-faint)",
              }}
            >
              <td
                className="mono p-3 uppercase break-words text-fg-faint"
                style={{ fontSize: 10.5, letterSpacing: "0.1em" }}
              >
                {columns[0]?.items[itemIdx]?.dimension ?? ""}
              </td>
              {columns.map((col, colIdx) => (
                <td
                  key={colIdx}
                  className="break-words p-3 text-center text-fg-secondary"
                  style={{ fontSize: 13.5 }}
                >
                  {col.items[itemIdx]?.value ?? "\u2014"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </NebCard>
  )
}

export function ComparisonBlock({ block }: ComparisonBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-5">
      {block.title && (
        <h3
          className="serif mb-4 text-fg"
          style={{
            fontSize: 22,
            lineHeight: 1.25,
            fontWeight: 500,
            letterSpacing: "-0.015em",
          }}
        >
          {block.title}
        </h3>
      )}
      {block.layout === "cards" ? (
        <CardsLayout columns={block.columns} isInView={isInView} />
      ) : (
        <TableLayout columns={block.columns} />
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
