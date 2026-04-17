import { motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { staggerItemVariants } from "@/features/study/lib/animationVariants"
import { SourceBadge } from "./SourceBadge"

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

const colorMap: Record<string, string> = {
  accent: "text-nebula-cyan",
  muted: "text-text-muted",
}

function CardsLayout({ columns, isInView }: { columns: ComparisonBlockProps["block"]["columns"]; isInView: boolean }) {
  return (
    <motion.div
      className="grid gap-4"
      style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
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
        <motion.div
          key={idx}
          className="rounded-lg border border-border bg-surface p-4"
          variants={staggerItemVariants}
        >
          <div
            className={`mb-3 border-b border-border pb-2 text-center font-semibold ${
              col.color ? colorMap[col.color] || "text-foreground" : "text-foreground"
            }`}
          >
            {col.label}
          </div>
          <div className="space-y-2">
            {col.items.map((item, itemIdx) => (
              <div key={itemIdx} className="flex justify-between text-sm">
                <span className="text-text-muted">{item.dimension}</span>
                <span className="text-text-secondary">{item.value}</span>
              </div>
            ))}
          </div>
        </motion.div>
      ))}
    </motion.div>
  )
}

function TableLayout({ columns }: { columns: ComparisonBlockProps["block"]["columns"] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            <th className="border-b border-border bg-surface-subtle p-3 text-left font-medium text-text-muted" />
            {columns.map((col, idx) => (
              <th
                key={idx}
                className={`border-b border-border bg-surface-subtle p-3 text-center font-semibold ${
                  col.color ? colorMap[col.color] || "text-foreground" : "text-foreground"
                }`}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {columns[0]?.items.map((_, itemIdx) => (
            <tr key={itemIdx} className="border-b border-border/50">
              <td className="p-3 text-text-muted">
                {columns[0].items[itemIdx].dimension}
              </td>
              {columns.map((col, colIdx) => (
                <td key={colIdx} className="p-3 text-center text-text-secondary">
                  {col.items[itemIdx]?.value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ComparisonBlock({ block }: ComparisonBlockProps) {
  const { ref, isInView } = useBlockInView()

  return (
    <div ref={ref} className="group my-4">
      {block.title && (
        <h3 className="mb-3 text-[16px] font-semibold leading-[26px] text-foreground">{block.title}</h3>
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