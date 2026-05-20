import { describe, expect, it } from "vitest"

import { isSafePattern, safeRegexTest } from "./safe-regex"

describe("isSafePattern", () => {
  it("accepts ordinary literal patterns", () => {
    expect(isSafePattern("INNER")).toBe(true)
    expect(isSafePattern("LEFT|RIGHT")).toBe(true)
    expect(isSafePattern("[a-z]+")).toBe(true)
    expect(isSafePattern("foo.*bar")).toBe(true)
  })

  it("rejects empty and oversized patterns", () => {
    expect(isSafePattern("")).toBe(false)
    expect(isSafePattern("a".repeat(201))).toBe(false)
  })

  it("rejects nested-quantifier ReDoS shapes", () => {
    expect(isSafePattern("(.+)+")).toBe(false)
    expect(isSafePattern("(.*)+")).toBe(false)
    expect(isSafePattern("(a+)+")).toBe(false)
    expect(isSafePattern("(a|a)*")).toBe(false)
    expect(isSafePattern("(a?)+")).toBe(false)
  })
})

describe("safeRegexTest", () => {
  it("matches a literal pattern case-insensitively", () => {
    expect(safeRegexTest("INNER", "inner")).toBe(true)
    expect(safeRegexTest("INNER", "outer")).toBe(false)
  })

  it("matches alternation patterns", () => {
    expect(safeRegexTest("LEFT|RIGHT", "LEFT")).toBe(true)
    expect(safeRegexTest("LEFT|RIGHT", "RIGHT")).toBe(true)
    expect(safeRegexTest("LEFT|RIGHT", "MIDDLE")).toBe(false)
  })

  it("requires the whole input to match (anchored)", () => {
    expect(safeRegexTest("INNER", "INNER JOIN")).toBe(false)
  })

  it("falls back to literal compare for dangerous patterns", () => {
    expect(safeRegexTest("(.+)+", "(.+)+")).toBe(true)
    expect(safeRegexTest("(.+)+", "anything")).toBe(false)
  })

  it("rejects oversized input strings", () => {
    expect(safeRegexTest("[a-z]+", "a".repeat(600))).toBe(false)
  })

  it("falls back when the regex itself fails to compile", () => {
    expect(safeRegexTest("[unterminated", "[unterminated")).toBe(true)
    expect(safeRegexTest("[unterminated", "something else")).toBe(false)
  })
})
