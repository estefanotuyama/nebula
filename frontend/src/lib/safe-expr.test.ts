import { describe, expect, it } from "vitest"

import { SafeExprError, safeEvaluate } from "./safe-expr"

describe("safeEvaluate — allowed expressions", () => {
  it("evaluates numeric literals", () => {
    expect(safeEvaluate("42", {})).toBe(42)
    expect(safeEvaluate("3.14", {})).toBeCloseTo(3.14)
  })

  it("resolves scope variables", () => {
    expect(safeEvaluate("n", { n: 7 })).toBe(7)
    expect(safeEvaluate("n + m", { n: 2, m: 3 })).toBe(5)
  })

  it("handles + - * / with correct precedence", () => {
    expect(safeEvaluate("2 + 3 * 4", {})).toBe(14)
    expect(safeEvaluate("(2 + 3) * 4", {})).toBe(20)
    expect(safeEvaluate("10 - 2 - 3", {})).toBe(5)
    expect(safeEvaluate("12 / 4 / 3", {})).toBe(1)
  })

  it("handles ^ as right-associative exponent", () => {
    expect(safeEvaluate("2 ^ 3", {})).toBe(8)
    expect(safeEvaluate("2 ^ 3 ^ 2", {})).toBe(512)
    expect(safeEvaluate("2 ^ 0", {})).toBe(1)
  })

  it("handles unary minus and plus", () => {
    expect(safeEvaluate("-5", {})).toBe(-5)
    expect(safeEvaluate("+5", {})).toBe(5)
    expect(safeEvaluate("-(2 + 3)", {})).toBe(-5)
    expect(safeEvaluate("--5", {})).toBe(5)
  })

  it("evaluates whitelisted functions", () => {
    expect(safeEvaluate("sqrt(16)", {})).toBe(4)
    expect(safeEvaluate("log(1)", {})).toBe(0)
    expect(safeEvaluate("ln(1)", {})).toBe(0)
    expect(safeEvaluate("log2(8)", {})).toBe(3)
    expect(safeEvaluate("log10(100)", {})).toBe(2)
    expect(safeEvaluate("min(1, 2, 3)", {})).toBe(1)
    expect(safeEvaluate("max(1, 2, 3)", {})).toBe(3)
    expect(safeEvaluate("abs(-7)", {})).toBe(7)
    expect(safeEvaluate("floor(3.7)", {})).toBe(3)
    expect(safeEvaluate("ceil(3.2)", {})).toBe(4)
    expect(safeEvaluate("round(3.5)", {})).toBe(4)
  })

  it("supports n * log2(n) for algorithm-complexity sliders", () => {
    expect(safeEvaluate("n * log2(n)", { n: 8 })).toBe(8 * 3)
    expect(safeEvaluate("n * log2(n)", { n: 1024 })).toBe(1024 * 10)
  })

  it("supports realistic seed expressions", () => {
    expect(safeEvaluate("unit * 0.05 + integration * 2 + e2e * 30", {
      unit: 100,
      integration: 10,
      e2e: 1,
    })).toBeCloseTo(100 * 0.05 + 10 * 2 + 1 * 30)
    expect(safeEvaluate("c * o", { c: 3, o: 4 })).toBe(12)
    expect(safeEvaluate("n * log(n)", { n: Math.E })).toBeCloseTo(Math.E)
    expect(safeEvaluate("h * 1 + (100 - h) * 100", { h: 80 })).toBe(80 + 20 * 100)
  })
})

describe("safeEvaluate — rejected inputs", () => {
  const reject = (expr: string, scope: Record<string, number> = {}) =>
    expect(() => safeEvaluate(expr, scope)).toThrow(SafeExprError)

  it("rejects calls to non-whitelisted functions", () => {
    reject("eval(1)")
    reject("Function(1)")
    reject("alert(1)")
    reject("fetch(1)")
    reject("constructor()")
  })

  it("rejects property access", () => {
    reject("Math.log(2)")
    reject("a.b", { a: 1 })
    reject("a['b']", { a: 1 })
    reject("(1).toString")
  })

  it("rejects assignments and comparisons", () => {
    reject("a = 1")
    reject("a == 1", { a: 1 })
    reject("a < 1", { a: 1 })
    reject("a > 1", { a: 1 })
  })

  it("rejects strings, template literals, and comments", () => {
    reject('"abc"')
    reject("'abc'")
    reject("`abc`")
    reject("1 /* comment */ + 2")
    reject("1 // comment")
  })

  it("rejects unknown identifiers when not in scope", () => {
    reject("x + 1")
    reject("undefined")
    reject("globalThis")
  })

  it("rejects malformed expressions", () => {
    reject("1 +")
    reject("(1 + 2")
    reject("1 2")
    reject("")
    reject(",")
    reject("min(,)")
  })

  it("rejects oversized expressions", () => {
    const big = "1+".repeat(150) + "1"
    reject(big)
  })

  it("rejects non-finite results", () => {
    reject("1 / 0")
    reject("log(0)")
  })

  it("rejects scope values that are not finite numbers", () => {
    reject("n + 1", { n: Number.NaN })
    reject("n + 1", { n: Number.POSITIVE_INFINITY })
  })
})
