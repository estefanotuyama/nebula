import { useMemo, useState } from "react"
import { Eyebrow, NebCard } from "@/components/atmosphere"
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

const subPanelStyle: React.CSSProperties = {
  background: "rgba(244, 245, 251, 0.03)",
  boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.06)",
}

const pillStyle: React.CSSProperties = {
  fontSize: 13,
  boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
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
                <span
                  className="mono text-fg-faint uppercase"
                  style={{ fontSize: 10.5, letterSpacing: "0.1em" }}
                >
                  {p.name}
                </span>
                <span
                  className="mono tabular-nums text-fg"
                  style={{ fontSize: 13 }}
                >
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
                className="h-px w-full cursor-pointer appearance-none rounded-sm bg-[image:linear-gradient(to_right,rgba(244,245,251,0.4)_0%,rgba(244,245,251,0.4)_var(--fill),rgba(244,245,251,0.08)_var(--fill),rgba(244,245,251,0.08)_100%)] outline-none [&::-moz-range-thumb]:h-3 [&::-moz-range-thumb]:w-3 [&::-moz-range-thumb]:appearance-none [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-none [&::-moz-range-thumb]:bg-fg [&::-moz-range-track]:bg-transparent [&::-webkit-slider-thumb]:h-3 [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-fg"
                style={{ "--fill": `${percentage}%` } as React.CSSProperties}
              />
            </div>
          )
        })}
      </div>

      <div
        className="mt-5 grid gap-2"
        style={{
          gridTemplateColumns: `repeat(${config.outputs.length}, 1fr)`,
        }}
      >
        {computedOutputs.map((output, i) => (
          <div
            key={i}
            className="rounded-md px-4 py-3 text-center"
            style={subPanelStyle}
          >
            <Eyebrow as="span">{output.label}</Eyebrow>
            <p
              className="mono tabular-nums mt-1 text-fg"
              style={{ fontSize: 22, fontWeight: 500 }}
            >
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
      <div className="flex gap-1 rounded-md p-1" style={subPanelStyle}>
        {(["a", "b"] as const).map((key) => {
          const opt = key === "a" ? config.option_a : config.option_b
          const isActive = active === key
          return (
            <button
              key={key}
              type="button"
              onClick={() => setActive(key)}
              className="flex-1 rounded-md px-3 py-1.5 transition-colors"
              style={{
                fontSize: 13,
                color: isActive ? "var(--fg)" : "var(--fg-muted)",
                background: isActive
                  ? "rgba(244, 245, 251, 0.06)"
                  : "transparent",
                boxShadow: isActive
                  ? "inset 0 0 0 1px rgba(244, 245, 251, 0.10)"
                  : undefined,
              }}
            >
              {opt.label}
            </button>
          )
        })}
      </div>

      <div className="mt-3 rounded-md px-4 py-3" style={subPanelStyle}>
        <p
          className="text-fg-secondary"
          style={{ fontSize: 13.5, lineHeight: 1.6 }}
        >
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

  const inputClass =
    "flex-1 rounded-md px-3 py-2 text-fg placeholder:text-fg-muted focus:outline-none"
  const inputStyle: React.CSSProperties = {
    fontSize: 14,
    background: "rgba(244, 245, 251, 0.04)",
    boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.08)",
  }

  return (
    <>
      <Eyebrow className="mb-1.5">{config.input_label}</Eyebrow>

      <div className="flex gap-2">
        {config.input_type === "select" && config.options ? (
          <select
            value={value}
            onChange={(e) => setValue(e.target.value)}
            className={inputClass}
            style={inputStyle}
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
            className={inputClass}
            style={inputStyle}
          />
        )}

        <button
          type="button"
          onClick={handleSubmit}
          disabled={!value.trim()}
          className="rounded-full px-4 py-1.5 text-fg transition-colors hover:bg-fg/10 disabled:opacity-40"
          style={pillStyle}
        >
          Run
        </button>
      </div>

      {result && (
        <div className="mt-3 rounded-md px-4 py-3" style={subPanelStyle}>
          <p
            className="serif text-fg"
            style={{ fontSize: 14.5, fontWeight: 500 }}
          >
            {result.output}
          </p>
          <p
            className="mt-1 text-fg-secondary"
            style={{ fontSize: 13.5, lineHeight: 1.55 }}
          >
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
        <span
          className="mono text-fg-faint uppercase"
          style={{ fontSize: 10.5, letterSpacing: "0.1em" }}
        >
          Step {step + 1} of {total}
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setStep((s) => s - 1)}
            disabled={step === 0}
            className="rounded-full px-3 py-1 text-fg-secondary transition-colors hover:text-fg disabled:opacity-40"
            style={pillStyle}
          >
            Prev
          </button>
          <button
            type="button"
            onClick={() => setStep((s) => s + 1)}
            disabled={step === total - 1}
            className="rounded-full px-3 py-1 text-fg-secondary transition-colors hover:text-fg disabled:opacity-40"
            style={pillStyle}
          >
            Next
          </button>
        </div>
      </div>

      <div className="mt-3 rounded-md px-4 py-3" style={subPanelStyle}>
        <p
          className="serif text-fg"
          style={{ fontSize: 15, fontWeight: 500 }}
        >
          {current.state}
        </p>
        <p
          className="mt-1 text-fg-secondary"
          style={{ fontSize: 13.5, lineHeight: 1.6 }}
        >
          {current.description}
        </p>

        {current.highlight.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {current.highlight.map((item) => (
              <span
                key={item}
                className="mono rounded-md px-2 py-0.5 text-fg"
                style={{
                  fontSize: 11,
                  background: "rgba(244, 245, 251, 0.06)",
                  boxShadow: "inset 0 0 0 1px rgba(244, 245, 251, 0.10)",
                }}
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
    <div className="group my-5">
      <NebCard padding="22px 24px">
        <Eyebrow>Interactive</Eyebrow>
        <p
          className="serif mt-2 text-fg"
          style={{ fontSize: 17, fontWeight: 500, lineHeight: 1.35 }}
        >
          {block.title}
        </p>
        <p
          className="serif mt-1 mb-5 italic text-fg-muted"
          style={{ fontSize: 14, lineHeight: 1.55 }}
        >
          {block.description}
        </p>

        {block.widget_type === "slider_chart" && <SliderChart block={block} />}
        {block.widget_type === "toggle_comparison" && (
          <ToggleComparison block={block} />
        )}
        {block.widget_type === "input_output" && <InputOutput block={block} />}
        {block.widget_type === "step_simulator" && (
          <StepSimulator block={block} />
        )}
      </NebCard>
      <SourceBadge sourceSlides={block.source_slides} />
    </div>
  )
}
