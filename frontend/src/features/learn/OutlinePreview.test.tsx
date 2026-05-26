import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { OutlinePreview } from "./OutlinePreview"
import type { StudyOutline } from "./useStudyPlanner"

const OUTLINE: StudyOutline = {
  title: "Database Normalization",
  scope_summary: "Covers 1NF, 2NF, 3NF.",
  core_insight: "Every fact lives in exactly one place.",
  prerequisites: ["SQL basics"],
  preamble_blocks: [
    { type: "text", brief: "Lead: motivate why normalization matters." },
  ],
  sections: [
    {
      heading: "Why normalize",
      color: "violet",
      learning_goal: "Explain update anomalies.",
      concepts: ["redundancy", "anomalies"],
      blocks: [
        { type: "text", brief: "Walk through a duplicated-row anomaly." },
        { type: "callout", brief: "Define 'update anomaly'." },
      ],
    },
    {
      heading: "First normal form",
      color: "cyan",
      learning_goal: "Recognize atomic columns.",
      concepts: ["atomicity"],
      blocks: [
        { type: "text", brief: "Define atomicity with a concrete example." },
        { type: "comparison", brief: "Contrast atomic vs non-atomic columns." },
      ],
    },
  ],
  estimated_block_count: 18,
}

describe("OutlinePreview", () => {
  it("renders title, scope, core insight, prerequisites, and sections", () => {
    render(
      <OutlinePreview
        outline={OUTLINE}
        isPlanning={false}
        isSubmitting={false}
        onConfirm={() => {}}
        onTweak={() => {}}
      />,
    )

    expect(screen.getByText("Database Normalization")).toBeInTheDocument()
    expect(screen.getByText("Covers 1NF, 2NF, 3NF.")).toBeInTheDocument()
    expect(
      screen.getByText("Every fact lives in exactly one place."),
    ).toBeInTheDocument()
    expect(screen.getByText("SQL basics")).toBeInTheDocument()
    expect(screen.getByText("Why normalize")).toBeInTheDocument()
    expect(screen.getByText("First normal form")).toBeInTheDocument()
    expect(screen.getByText("redundancy · anomalies")).toBeInTheDocument()
  })

  it("does not render the prerequisites block when empty", () => {
    render(
      <OutlinePreview
        outline={{ ...OUTLINE, prerequisites: [] }}
        isPlanning={false}
        isSubmitting={false}
        onConfirm={() => {}}
        onTweak={() => {}}
      />,
    )

    expect(
      screen.queryByText("What you should already know"),
    ).not.toBeInTheDocument()
  })

  it("calls onConfirm when the primary button is clicked", async () => {
    const onConfirm = vi.fn()
    render(
      <OutlinePreview
        outline={OUTLINE}
        isPlanning={false}
        isSubmitting={false}
        onConfirm={onConfirm}
        onTweak={() => {}}
      />,
    )

    await userEvent.click(screen.getByRole("button", { name: /Looks good/ }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it("submits feedback when Tweak then Replan is used", async () => {
    const onTweak = vi.fn()
    render(
      <OutlinePreview
        outline={OUTLINE}
        isPlanning={false}
        isSubmitting={false}
        onConfirm={() => {}}
        onTweak={onTweak}
      />,
    )

    await userEvent.click(screen.getByRole("button", { name: /Tweak the plan/ }))
    const textarea = await screen.findByPlaceholderText(/What should change/)
    await userEvent.type(textarea, "Skip section 2")
    await userEvent.click(screen.getByRole("button", { name: "Replan" }))

    expect(onTweak).toHaveBeenCalledWith("Skip section 2")
  })

  it("disables actions while submitting", () => {
    render(
      <OutlinePreview
        outline={OUTLINE}
        isPlanning={false}
        isSubmitting={true}
        onConfirm={() => {}}
        onTweak={() => {}}
      />,
    )

    expect(screen.getByRole("button", { name: /Creating study/ })).toBeDisabled()
    expect(screen.getByRole("button", { name: /Tweak the plan/ })).toBeDisabled()
  })
})
