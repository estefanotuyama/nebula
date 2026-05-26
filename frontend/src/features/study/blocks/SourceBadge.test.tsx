import { render } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { SourceBadge } from "./SourceBadge"

describe("SourceBadge", () => {
  it("renders nothing when sourceSlides is null (topic-mode study)", () => {
    // Regression: topic-mode studies have no slides — the backend emits
    // `source_slides: null`, not `[]`. Crashed on `sourceSlides.length` before.
    const { container } = render(<SourceBadge sourceSlides={null} />)
    expect(container.firstChild).toBeNull()
  })

  it("renders nothing when sourceSlides is empty", () => {
    const { container } = render(<SourceBadge sourceSlides={[]} />)
    expect(container.firstChild).toBeNull()
  })

  it("renders one badge per slide number", () => {
    const { getByText } = render(<SourceBadge sourceSlides={[3, 7]} />)
    expect(getByText("s.3")).toBeInTheDocument()
    expect(getByText("s.7")).toBeInTheDocument()
  })
})
