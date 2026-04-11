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

interface SliderChartBlock {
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

interface ToggleComparisonBlock {
  type: "interactive"
  title: string
  description: string
  widget_type: "toggle_comparison"
  config: {
    option_a: { label: string; content: string }
    option_b: { label: string; content: string }
  }
  source_slides: number[]
}

interface InputOutputBlock {
  type: "interactive"
  title: string
  description: string
  widget_type: "input_output"
  config: {
    input_label: string
    input_type: "text" | "number" | "select"
    options: string[] | null
    cases: { input_match: string; output: string; explanation: string }[]
  }
  source_slides: number[]
}

interface StepSimulatorBlock {
  type: "interactive"
  title: string
  description: string
  widget_type: "step_simulator"
  config: {
    steps: { state: string; description: string; highlight: string[] }[]
  }
  source_slides: number[]
}

type InteractiveBlockData =
  | SliderChartBlock
  | ToggleComparisonBlock
  | InputOutputBlock
  | StepSimulatorBlock

interface InteractiveBlockProps {
  block: InteractiveBlockData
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

function SliderChart({ block }: { block: SliderChartBlock }) {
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
    <>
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
                className="h-1 w-full cursor-pointer appearance-none rounded-sm bg-[image:linear-gradient(to_right,var(--text-muted)_0%,var(--text-muted)_var(--fill),var(--slider-track)_var(--fill),var(--slider-track)_100%)] outline-none [&::-moz-range-thumb]:h-4 [&::-moz-range-thumb]:w-4 [&::-moz-range-thumb]:appearance-none [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-none [&::-moz-range-thumb]:bg-text-muted [&::-moz-range-track]:bg-transparent [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-text-muted"
                style={{ "--fill": `${percentage}%` } as React.CSSProperties}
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
    </>
  )
}

function ToggleComparison({ block }: { block: ToggleComparisonBlock }) {
  const [active, setActive] = useState<"a" | "b">("a")
  const { config } = block
  const current = active === "a" ? config.option_a : config.option_b

  return (
    <>
      <div className="flex gap-1 rounded-lg bg-surface-subtle p-1">
        <button
          type="button"
          onClick={() => setActive("a")}
          className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
            active === "a"
              ? "bg-surface text-foreground shadow-sm"
              : "text-text-muted hover:text-text-secondary"
          }`}
        >
          {config.option_a.label}
        </button>
        <button
          type="button"
          onClick={() => setActive("b")}
          className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
            active === "b"
              ? "bg-surface text-foreground shadow-sm"
              : "text-text-muted hover:text-text-secondary"
          }`}
        >
          {config.option_b.label}
        </button>
      </div>

      <div className="mt-3 rounded-lg border border-border bg-surface-subtle px-4 py-3">
        <p className="text-[13px] leading-relaxed text-text-secondary">
          {current.content}
        </p>
      </div>
    </>
  )
}

function InputOutput({ block }: { block: InputOutputBlock }) {
  const [value, setValue] = useState("")
  const [result, setResult] = useState<{
    output: string
    explanation: string
  } | null>(null)

  const { config } = block

  function handleSubmit() {
    const trimmed = value.trim()
    if (!trimmed) return

    const matched = config.cases.find((c) => {
      try {
        return new RegExp(`^${c.input_match}$`, "i").test(trimmed)
      } catch {
        return c.input_match.toLowerCase() === trimmed.toLowerCase()
      }
    })

    setResult(
      matched
        ? { output: matched.output, explanation: matched.explanation }
        : { output: "No match found", explanation: "Try a different input." },
    )
  }

  return (
    <>
      <label className="mb-1.5 block text-[12.5px] font-medium text-text-secondary">
        {config.input_label}
      </label>

      <div className="flex gap-2">
        {config.input_type === "select" && config.options ? (
          <select
            value={value}
            onChange={(e) => setValue(e.target.value)}
            className="flex-1 rounded-lg border border-border bg-transparent px-3 py-2 text-sm text-foreground focus:border-text-muted focus:outline-none"
          >
            <option value="">Select...</option>
            {config.options.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        ) : (
          <input
            type={config.input_type === "number" ? "number" : "text"}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="Enter a value..."
            className="flex-1 rounded-lg border border-border bg-transparent px-3 py-2 text-sm text-foreground placeholder:text-text-muted focus:border-text-muted focus:outline-none"
          />
        )}

        <button
          type="button"
          onClick={handleSubmit}
          disabled={!value.trim()}
          className="rounded-lg bg-surface-subtle px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-border disabled:opacity-40"
        >
          Run
        </button>
      </div>

      {result && (
        <div className="mt-3 rounded-lg border border-border bg-surface-subtle px-4 py-3">
          <p className="text-sm font-medium text-foreground">{result.output}</p>
          <p className="mt-1 text-[13px] text-text-secondary">
            {result.explanation}
          </p>
        </div>
      )}
    </>
  )
}

function StepSimulator({ block }: { block: StepSimulatorBlock }) {
  const [step, setStep] = useState(0)
  const { config } = block
  const current = config.steps[step]
  const total = config.steps.length

  return (
    <>
      <div className="flex items-center justify-between">
        <span className="text-[12.5px] font-medium text-text-muted">
          Step {step + 1} of {total}
        </span>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={() => setStep((s) => s - 1)}
            disabled={step === 0}
            className="rounded-md bg-surface-subtle px-3 py-1 text-sm font-medium text-foreground transition-colors hover:bg-border disabled:opacity-40"
          >
            Prev
          </button>
          <button
            type="button"
            onClick={() => setStep((s) => s + 1)}
            disabled={step === total - 1}
            className="rounded-md bg-surface-subtle px-3 py-1 text-sm font-medium text-foreground transition-colors hover:bg-border disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      <div className="mt-3 rounded-lg border border-border bg-surface-subtle px-4 py-3">
        <p className="text-sm font-semibold text-foreground">{current.state}</p>
        <p className="mt-1 text-[13px] leading-relaxed text-text-secondary">
          {current.description}
        </p>

        {current.highlight.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {current.highlight.map((item) => (
              <span
                key={item}
                className="rounded-md bg-nebula-cyan-bg px-2 py-0.5 text-[11px] font-medium text-nebula-cyan"
              >
                {item}
              </span>
            ))}
          </div>
        )}
      </div>
    </>
  )
}

export function InteractiveBlock({ block }: InteractiveBlockProps) {
  return (
    <div className="group my-[26px] rounded-[10px] border border-border bg-surface p-[22px]">
      <p className="mb-0.5 text-sm font-semibold text-foreground">
        {block.title}
      </p>
      <p className="mb-[18px] text-[13px] leading-normal text-text-muted">
        {block.description}
      </p>

      {block.widget_type === "slider_chart" && (
        <SliderChart block={block} />
      )}
      {block.widget_type === "toggle_comparison" && (
        <ToggleComparison block={block} />
      )}
      {block.widget_type === "input_output" && (
        <InputOutput block={block} />
      )}
      {block.widget_type === "step_simulator" && (
        <StepSimulator block={block} />
      )}

      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
