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

// v2: cards get a thin top accent stripe (cycled through brand + accents) so
// the columns are immediately distinguishable; dimensions stack as
// label-over-value pairs with an uppercase eyebrow on the dimension.
const accentCycle = [
  { stripe: "bg-nebula-violet", text: "text-nebula-violet" },
  { stripe: "bg-nebula-amber", text: "text-nebula-amber" },
  { stripe: "bg-nebula-cyan", text: "text-nebula-cyan" },
  { stripe: "bg-nebula-emerald", text: "text-nebula-emerald" },
  { stripe: "bg-nebula-rose", text: "text-nebula-rose" },
]

const colorMap: Record<string, { stripe: string; text: string }> = {
  accent: { stripe: "bg-nebula-cyan", text: "text-nebula-cyan" },
  muted: { stripe: "bg-text-muted", text: "text-text-muted" },
}

function CardsLayout({ columns, isInView }: { columns: ComparisonBlockProps["block"]["columns"]; isInView: boolean }) {
  return (
    <motion.div
      className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3"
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
      {columns.map((col, idx) => {
        const accent = col.color
          ? colorMap[col.color] ?? accentCycle[idx % accentCycle.length]
          : accentCycle[idx % accentCycle.length]
        return (
          <motion.div
            key={idx}
            className="overflow-hidden rounded-xl border border-border-subtle bg-surface"
            variants={staggerItemVariants}
          >
            <div className={`h-[3px] w-full ${accent.stripe}`} />
            <div className="p-5">
              <div
                className={`mb-4 text-[13px] font-semibold break-words ${accent.text}`}
              >
                {col.label}
              </div>
              <div className="flex flex-col gap-3">
                {col.items.map((item, itemIdx) => (
                  <div key={itemIdx}>
                    <p className="m-0 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-text-muted">
                      {item.dimension}
                    </p>
                    <p className="mt-0.5 break-words text-[13.5px] text-text-secondary">
                      {item.value}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </motion.div>
        )
      })}
    </motion.div>
  )
}

function TableLayout({ columns }: { columns: ComparisonBlockProps["block"]["columns"] }) {
  const maxItems = Math.max(...columns.map((col) => col.items.length))

  return (
    <div className="overflow-hidden rounded-xl border border-border-subtle">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            <th className="bg-surface-subtle p-3 text-left text-[10.5px] font-semibold uppercase tracking-[0.1em] text-text-muted" />
            {columns.map((col, idx) => {
              const accent = col.color
                ? colorMap[col.color] ?? accentCycle[idx % accentCycle.length]
                : accentCycle[idx % accentCycle.length]
              return (
                <th
                  key={idx}
                  className={`bg-surface-subtle p-3 text-center text-[13px] font-semibold break-words ${accent.text}`}
                >
                  {col.label}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: maxItems }, (_, itemIdx) => (
            <tr key={itemIdx} className="border-t border-border-subtle">
              <td className="p-3 text-[10.5px] font-semibold uppercase tracking-[0.1em] break-words text-text-muted">
                {columns[0]?.items[itemIdx]?.dimension ?? ""}
              </td>
              {columns.map((col, colIdx) => (
                <td key={colIdx} className="p-3 text-center break-words text-[13.5px] text-text-secondary">
                  {col.items[itemIdx]?.value ?? "\u2014"}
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
        <h3 className="mb-3 font-editorial text-[22px] font-medium leading-tight tracking-[-0.01em] text-foreground">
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
