import { describe, it, expect } from "vitest"
import { deriveSectionColors } from "./sectionColors"

describe("deriveSectionColors", () => {
  it("returns empty array for empty blocks", () => {
    expect(deriveSectionColors([])).toEqual([])
  })

  it("returns null for blocks before any heading", () => {
    const blocks = [
      { type: "text" },
      { type: "callout" },
    ]
    expect(deriveSectionColors(blocks)).toEqual([null, null])
  })

  it("propagates h1 color to following blocks", () => {
    const blocks = [
      { type: "heading", level: "1", color: "cyan" },
      { type: "text" },
      { type: "key_points" },
    ]
    expect(deriveSectionColors(blocks)).toEqual(["cyan", "cyan", "cyan"])
  })

  it("h2 overrides previous section color", () => {
    const blocks = [
      { type: "heading", level: "1", color: "cyan" },
      { type: "text" },
      { type: "heading", level: "2", color: "violet" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual(["cyan", "cyan", "violet", "violet"])
  })

  it("h3 does not override section color", () => {
    const blocks = [
      { type: "heading", level: "1", color: "cyan" },
      { type: "heading", level: "3", color: "rose" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual(["cyan", "cyan", "cyan"])
  })

  it("ignores invalid color names", () => {
    const blocks = [
      { type: "heading", level: "1", color: "banana" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual([null, null])
  })

  it("handles heading without color field", () => {
    const blocks = [
      { type: "heading", level: "1" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual([null, null])
  })

  it("handles heading with null color", () => {
    const blocks = [
      { type: "heading", level: "1", color: "emerald" },
      { type: "text" },
      { type: "heading", level: "2", color: null },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual(["emerald", "emerald", "emerald", "emerald"])
  })

  it("supports numeric level values", () => {
    const blocks = [
      { type: "heading", level: 1, color: "violet" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual(["violet", "violet"])
  })

  it("cycles through multiple sections correctly", () => {
    const blocks = [
      { type: "heading", level: "1", color: "emerald" },
      { type: "text" },
      { type: "heading", level: "2", color: "amber" },
      { type: "text" },
      { type: "heading", level: "1", color: "rose" },
      { type: "text" },
    ]
    expect(deriveSectionColors(blocks)).toEqual([
      "emerald", "emerald", "amber", "amber", "rose", "rose",
    ])
  })
})
