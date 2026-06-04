import { describe, expect, it } from "vitest"

import {
  getBlockAccent,
  getCalloutAccent,
  getComparisonAccent,
  sectionColorToStudyAccent,
} from "./cardAccents"

describe("cardAccents", () => {
  it("maps callout variants to semantic accents", () => {
    expect(getCalloutAccent("definition")).toBe("periwinkle")
    expect(getCalloutAccent("info")).toBe("periwinkle")
    expect(getCalloutAccent("tip")).toBe("mint")
    expect(getCalloutAccent("warning")).toBe("apricot")
    expect(getCalloutAccent("example")).toBe("gold")
  })

  it("maps study block types to accents", () => {
    expect(getBlockAccent("key_points")).toBe("gold")
    expect(getBlockAccent("quiz")).toBe("mint")
    expect(getBlockAccent("formula")).toBe("lilac")
    expect(getBlockAccent("code")).toBe("cyan")
    expect(getBlockAccent("misconception")).toBe("rose")
  })

  it("rotates comparison card accents predictably", () => {
    expect([
      getComparisonAccent(0),
      getComparisonAccent(1),
      getComparisonAccent(2),
      getComparisonAccent(3),
      getComparisonAccent(4),
    ]).toEqual(["periwinkle", "mint", "gold", "lilac", "periwinkle"])
  })

  it("maps existing section colors to study accents", () => {
    expect(sectionColorToStudyAccent("emerald")).toBe("mint")
    expect(sectionColorToStudyAccent("amber")).toBe("gold")
    expect(sectionColorToStudyAccent("rose")).toBe("rose")
    expect(sectionColorToStudyAccent("cyan")).toBe("cyan")
    expect(sectionColorToStudyAccent("violet")).toBe("lilac")
    expect(sectionColorToStudyAccent("slate")).toBe("periwinkle")
    expect(sectionColorToStudyAccent(undefined)).toBeUndefined()
  })
})
