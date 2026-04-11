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
  green: "text-nebula-green",
  amber: "text-nebula-amber",
  red: "text-nebula-red",
  cyan: "text-nebula-cyan",
  neutral: "text-nebula-neutral",
}

function CardsLayout({ columns }: { columns: ComparisonBlockProps["block"]["columns"] }) {
  return (
    <div className="grid gap-4" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}>
      {columns.map((col, idx) => (
        <div
          key={idx}
          className="rounded-lg border border-border bg-surface p-4"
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
        </div>
      ))}
    </div>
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
  return (
    <div className="group my-[18px]">
      {block.title && (
        <h3 className="mb-3 text-lg font-semibold text-foreground">{block.title}</h3>
      )}
      {block.layout === "cards" ? (
        <CardsLayout columns={block.columns} />
      ) : (
        <TableLayout columns={block.columns} />
      )}
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}