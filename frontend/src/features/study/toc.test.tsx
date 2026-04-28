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

  it("shows the active section label in the pill trigger", () => {
    render(
      <StudyOutline sections={sections} activeId="details" onJump={() => {}} />,
    )

    expect(screen.getByText("Details")).toBeInTheDocument()
    expect(screen.getByText(/§2 \/ 3/)).toBeInTheDocument()
  })

  it("opens the overlay panel and lists all sections when clicked", async () => {
    render(
      <StudyOutline sections={sections} activeId="intro" onJump={() => {}} />,
    )

    await userEvent.click(screen.getAllByRole("button")[0])

    const dialog = screen.getByRole("dialog")
    expect(dialog).toBeInTheDocument()
    expect(within(dialog).getByRole("button", { name: /Intro/ })).toBeInTheDocument()
    expect(within(dialog).getByRole("button", { name: /Details/ })).toBeInTheDocument()
    expect(within(dialog).getByRole("button", { name: /Quiz/ })).toBeInTheDocument()
  })

  it("calls onJump with the section id when a row is clicked", async () => {
    const onJump = vi.fn()
    render(
      <StudyOutline sections={sections} activeId="intro" onJump={onJump} />,
    )

    await userEvent.click(screen.getAllByRole("button")[0])
    const dialog = screen.getByRole("dialog")
    await userEvent.click(within(dialog).getByRole("button", { name: /Quiz/ }))

    expect(onJump).toHaveBeenCalledWith("quiz")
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
