import { act, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { StudyOutline } from "@/features/study/StudyOutline"
import { deriveToc, useActiveSection } from "./toc"

afterEach(() => {
  document.body.innerHTML = ""
})

describe("deriveToc", () => {
  it("extracts level 1 and 2 headings with stable fallback ids", () => {
    const result = deriveToc([
      { type: "heading", id: "h-1", level: "1", text: "Intro" },
      { type: "text", id: "t-1" },
      { type: "heading", level: 2, text: "Round Robin" },
      { type: "heading", level: 3, text: "Ignored" },
    ])

    expect(result).toEqual([
      { id: "h-1", label: "Intro", level: 1 },
      { id: "section-2", label: "Round Robin", level: 2 },
    ])
  })
})

describe("StudyOutline", () => {
  const sections = [
    { id: "intro", label: "Intro", level: 1 as const },
    { id: "details", label: "Details", level: 2 as const },
    { id: "quiz", label: "Quiz", level: 1 as const },
  ]

  it("renders the active section, section count, and read count in the pill", () => {
    render(
      <StudyOutline
        sections={sections}
        activeId="details"
        onJump={() => {}}
      />,
    )

    const pill = screen.getByRole("button", { name: /Details/ })
    expect(pill).toHaveTextContent("§2 / 3")
    expect(pill).toHaveTextContent("1/3 read")
  })

  it("truncates long labels in the pill and wraps them in the overlay", async () => {
    const user = userEvent.setup()
    const longSections = [
      {
        id: "long",
        label: "Ordenação por Comparação: O(n log n) e os limites",
        level: 1 as const,
      },
      {
        id: "merge",
        label: "Merge Sort: Dividir para Conquistar",
        level: 1 as const,
      },
    ]

    render(
      <StudyOutline
        sections={longSections}
        activeId="long"
        onJump={() => {}}
      />,
    )

    const pillLabel = screen.getByText(
      "Ordenação por Comparação: O(n log n) e os limites",
    )
    expect(pillLabel).toHaveClass("truncate")

    await user.click(screen.getByRole("button", { name: /Ordenação/ }))

    const dialog = screen.getByRole("dialog", { name: "Outline" })
    expect(
      within(dialog).getByRole("button", {
        name: /Ordenação por Comparação: O\(n log n\) e os limites/,
      }),
    ).toBeInTheDocument()
  })

  it("toggles the overlay from the pill", async () => {
    const user = userEvent.setup()
    render(
      <StudyOutline
        sections={sections}
        activeId="intro"
        onJump={() => {}}
      />,
    )

    const pill = screen.getByRole("button", { name: /Intro/ })

    await user.click(pill)
    expect(screen.getByRole("dialog", { name: "Outline" })).toBeInTheDocument()

    await user.click(pill)
    expect(screen.queryByRole("dialog", { name: "Outline" })).not.toBeInTheDocument()
  })

  it("opens with O and closes with Escape while returning focus to the pill", async () => {
    const user = userEvent.setup()
    render(
      <StudyOutline
        sections={sections}
        activeId="details"
        onJump={() => {}}
      />,
    )

    await user.keyboard("o")

    const dialog = screen.getByRole("dialog", { name: "Outline" })
    expect(dialog).toBeInTheDocument()
    expect(within(dialog).getByRole("button", { name: /Details/ })).toHaveFocus()

    await user.keyboard("{Escape}")

    const pill = screen.getByRole("button", { name: /Details/ })
    expect(screen.queryByRole("dialog", { name: "Outline" })).not.toBeInTheDocument()
    expect(pill).toHaveFocus()
  })

  it("closes when the backdrop is clicked", async () => {
    const user = userEvent.setup()
    render(
      <StudyOutline
        sections={sections}
        activeId="intro"
        onJump={() => {}}
      />,
    )

    await user.click(screen.getByRole("button", { name: /Intro/ }))
    await user.click(screen.getByRole("button", { name: "Close outline" }))

    expect(screen.queryByRole("dialog", { name: "Outline" })).not.toBeInTheDocument()
  })

  it("jumps to a section and closes the overlay", async () => {
    const user = userEvent.setup()
    const onJump = vi.fn()
    render(
      <StudyOutline
        sections={sections}
        activeId="intro"
        onJump={onJump}
      />,
    )

    await user.click(screen.getByRole("button", { name: /Intro/ }))
    await user.click(
      within(screen.getByRole("dialog", { name: "Outline" })).getByRole("button", {
        name: /Details/,
      }),
    )

    expect(onJump).toHaveBeenCalledWith("details")
    expect(screen.queryByRole("dialog", { name: "Outline" })).not.toBeInTheDocument()
  })
})

describe("useActiveSection", () => {
  function Probe({
    sectionIds,
    scrollEl,
  }: {
    sectionIds: string[]
    scrollEl: HTMLElement | null
  }) {
    const activeId = useActiveSection(sectionIds, scrollEl)
    return <span data-testid="active">{activeId ?? "none"}</span>
  }

  it("updates active section when scroll moves past the trigger line", () => {
    const scrollEl = document.createElement("div")
    Object.defineProperty(scrollEl, "clientHeight", { value: 100, configurable: true })
    scrollEl.getBoundingClientRect = () => ({
      top: 0,
      left: 0,
      right: 0,
      bottom: 100,
      width: 100,
      height: 100,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    })
    document.body.appendChild(scrollEl)

    const positions: Record<string, number> = {
      a: -20,
      b: 80,
      c: 200,
    }

    for (const id of ["a", "b", "c"]) {
      const section = document.createElement("section")
      section.id = id
      section.getBoundingClientRect = () => ({
        top: positions[id],
        left: 0,
        right: 0,
        bottom: positions[id] + 30,
        width: 100,
        height: 30,
        x: 0,
        y: positions[id],
        toJSON: () => ({}),
      })
      document.body.appendChild(section)
    }

    render(<Probe sectionIds={["a", "b", "c"]} scrollEl={scrollEl} />)

    expect(screen.getByTestId("active")).toHaveTextContent("a")

    act(() => {
      positions.b = 20
      scrollEl.dispatchEvent(new Event("scroll"))
    })

    expect(screen.getByTestId("active")).toHaveTextContent("b")
  })
})
