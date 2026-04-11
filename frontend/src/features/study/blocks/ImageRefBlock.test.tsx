import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { ImageRefBlock } from "./ImageRefBlock"

describe("ImageRefBlock", () => {
  it("renders alt text and explanation", () => {
    render(
      <ImageRefBlock
        block={{
          type: "image_ref",
          slide_number: 3,
          image_index: 0,
          alt_text: "Architecture diagram",
          explanation: "Shows the system components",
          source_slides: [3],
        }}
      />
    )

    expect(screen.getByText("Architecture diagram")).toBeInTheDocument()
    expect(screen.getByText("Shows the system components")).toBeInTheDocument()
  })

  it("renders source badge", () => {
    render(
      <ImageRefBlock
        block={{
          type: "image_ref",
          slide_number: 5,
          image_index: 1,
          alt_text: "Chart",
          explanation: "Revenue chart",
          source_slides: [5],
        }}
      />
    )

    expect(screen.getByText("s.5")).toBeInTheDocument()
  })
})
