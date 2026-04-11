import { useMemo, useState } from "react"
import { SourceBadge } from "./SourceBadge"

interface Parameter {
  name: string
  variable: string
  min: number
  max: number
  step: number
  default: number
}

interface Output {
  label: string
  expression: string
  chart_type: string | null
}

interface InteractiveBlockProps {
  block: {
    type: "interactive"
    title: string
    description: string
    widget_type: "slider_chart"
    config: {
      parameters: Parameter[]
      outputs: Output[]
    }
    source_slides: number[]
  }
}

function evaluate(
  expression: string,
  values: Record<string, number>,
): string {
  try {
    const keys = Object.keys(values)
    const vals = keys.map((k) => values[k])
    const fn = new Function(...keys, `return ${expression}`)
    const result = fn(...vals)
    return typeof result === "number"
      ? Math.round(result).toLocaleString()
      : String(result)
  } catch {
    return "0"
  }
}

export function InteractiveBlock({ block }: InteractiveBlockProps) {
  const { config } = block

  const [values, setValues] = useState<Record<string, number>>(() =>
    Object.fromEntries(
      config.parameters.map((p) => [p.variable, p.default]),
    ),
  )

  const computedOutputs = useMemo(
    () =>
      config.outputs.map((output) => ({
        label: output.label,
        value: evaluate(output.expression, values),
      })),
    [config.outputs, values],
  )

  return (
    <div className="group my-[26px] rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-0.5 text-sm font-semibold text-foreground">
        {block.title}
      </p>
      <p className="mb-[18px] text-[13px] leading-normal text-text-muted">
        {block.description}
      </p>

      <div className="flex flex-col gap-4">
        {config.parameters.map((p) => {
          const percentage =
            ((values[p.variable] - p.min) / (p.max - p.min)) * 100

          return (
            <div key={p.variable}>
              <div className="mb-1.5 flex justify-between">
                <span className="text-[12.5px] font-medium text-text-secondary">
                  {p.name}
                </span>
                <span className="font-mono text-[13px] font-semibold text-foreground">
                  {values[p.variable]}
                </span>
              </div>
              <input
                type="range"
                min={p.min}
                max={p.max}
                step={p.step}
                value={values[p.variable]}
                aria-label={p.name}
                onChange={(e) =>
                  setValues((prev) => ({
                    ...prev,
                    [p.variable]: Number(e.target.value),
                  }))
                }
                className="h-1 w-full cursor-pointer appearance-none rounded-sm outline-none [&::-moz-range-thumb]:h-4 [&::-moz-range-thumb]:w-4 [&::-moz-range-thumb]:appearance-none [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-none [&::-moz-range-thumb]:bg-text-muted [&::-moz-range-track]:bg-transparent [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-text-muted"
                style={{
                  background: `linear-gradient(to right, var(--text-muted) 0%, var(--text-muted) ${percentage}%, rgba(255,255,255,0.04) ${percentage}%, rgba(255,255,255,0.04) 100%)`,
                }}
              />
            </div>
          )
        })}
      </div>

      <div
        className="mt-[18px] grid gap-2"
        style={{
          gridTemplateColumns: `repeat(${config.outputs.length}, 1fr)`,
        }}
      >
        {computedOutputs.map((output, i) => (
          <div
            key={i}
            className="rounded-md bg-black/25 px-3.5 py-3 text-center"
          >
            <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-text-muted">
              {output.label}
            </p>
            <p className="font-mono text-xl font-semibold text-foreground">
              {output.value}
            </p>
          </div>
        ))}
      </div>

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
