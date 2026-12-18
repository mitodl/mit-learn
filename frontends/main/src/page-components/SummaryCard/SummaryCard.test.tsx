import React from "react"
import { RiBookmarkLine } from "@remixicon/react"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import { SummaryCard, SummaryCardSkeleton } from "./SummaryCard"
import type { Layout, SummaryCardProps } from "./SummaryCard"

const LAYOUTS: Layout[] = ["large", "medium", "row-compact", "row-adaptive"]

const fullProps = (overrides: Partial<SummaryCardProps> = {}) => {
  const onSave = jest.fn()
  const props: SummaryCardProps = {
    title: "Supply Chain Analytics",
    href: "/courses/supply-chain",
    eyebrow: "Course",
    subtitle: "Models and tools behind global supply chains.",
    details: [
      { label: "Starts", value: "Anytime" },
      { label: "Format", value: "Online" },
    ],
    visual: { kind: "date", date: "2026-10-27T15:00:00Z" },
    price: {
      amount: "$3,750",
      badges: [{ text: "Professional Certificate", strong: true }],
    },
    actions: [
      {
        label: "Bookmark: Supply Chain Analytics",
        icon: <RiBookmarkLine aria-hidden />,
        filled: false,
        popup: "dialog",
        onClick: onSave,
      },
    ],
    layout: "large",
    headingLevel: 3,
    ...overrides,
  }
  return { props, onSave }
}

const titleLink = () => screen.getByRole("link", { name: /Supply Chain/ })

/** The text of each element the title link is described by, in order. */
const descriptionParts = () =>
  (titleLink().getAttribute("aria-describedby") ?? "")
    .split(" ")
    .filter(Boolean)
    .map((id) => document.getElementById(id)?.textContent)

describe("SummaryCard", () => {
  test.each(LAYOUTS)("%s shows every part it is given", (layout) => {
    const { props } = fullProps({ layout })
    renderWithProviders(<SummaryCard {...props} />)

    const heading = screen.getByRole("heading", { level: 3 })
    expect(within(heading).getByRole("link")).toHaveAttribute(
      "href",
      "/courses/supply-chain",
    )
    expect(screen.getByText("Course")).toBeInTheDocument()
    expect(screen.getByText(props.subtitle!)).toBeInTheDocument()
    expect(screen.getByText("Anytime")).toBeInTheDocument()
    expect(screen.getByText("$3,750")).toBeInTheDocument()
    expect(screen.getByText("Professional Certificate")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Bookmark: Supply Chain Analytics" }),
    ).toBeInTheDocument()
  })

  test.each(LAYOUTS)("%s leaves out the parts it isn't given", (layout) => {
    renderWithProviders(
      <SummaryCard
        title="Supply Chain Analytics"
        href="/courses/supply-chain"
        layout={layout}
        headingLevel={3}
      />,
    )
    const card = screen.getByRole("article")
    expect(within(card).getByRole("link")).toBeInTheDocument()
    expect(within(card).queryByRole("button")).toBeNull()
    expect(within(card).queryByRole("img")).toBeNull()
    expect(card.querySelector("dl")).toBeNull()
    expect(card.querySelector("time")).toBeNull()
    expect(titleLink()).not.toHaveAttribute("aria-describedby")
  })

  test("with no href, the title is a heading without a link", () => {
    const { props } = fullProps({ href: undefined })
    renderWithProviders(<SummaryCard {...props} />)

    const heading = screen.getByRole("heading", { level: 3, name: props.title })
    expect(heading.querySelector("a")).toBeNull()
  })

  test("the title is described by the parts shown, in reading order", () => {
    const { props } = fullProps()
    renderWithProviders(<SummaryCard {...props} />)
    const parts = descriptionParts()
    expect(parts).toHaveLength(5)
    // The date tile, then eyebrow, subtitle, details and price.
    expect(parts[1]).toBe("Course")
    expect(parts[2]).toBe(props.subtitle)
    expect(parts[3]).toContain("Starts:")
    expect(parts[3]).toContain("Online")
    expect(parts[4]).toBe("$3,750Professional Certificate")
  })

  test("the description leaves out parts the card doesn't show", () => {
    const { props } = fullProps({
      subtitle: undefined,
      price: undefined,
      visual: undefined,
    })
    renderWithProviders(<SummaryCard {...props} />)
    expect(descriptionParts()).toEqual([
      "Course",
      expect.stringContaining("Starts:"),
    ])
  })

  test.each(["inline", "labelled"] as const)(
    "%s details keep their labels for assistive technology",
    (detailsStyle) => {
      const { props } = fullProps({ detailsStyle })
      renderWithProviders(<SummaryCard {...props} />)
      const terms = screen.getAllByRole("term")
      expect(terms.map((t) => t.textContent)).toEqual(["Starts:", "Format:"])
    },
  )

  test("actions say their state in their label and don't follow the link", async () => {
    const onLinkClick = jest.fn((event: React.MouseEvent) =>
      event.preventDefault(),
    )
    const { props, onSave } = fullProps({ onLinkClick })
    props.actions = [
      {
        ...props.actions![0],
        label: "Bookmarked: Supply Chain Analytics",
        filled: true,
      },
    ]
    renderWithProviders(<SummaryCard {...props} />)
    const button = screen.getByRole("button", {
      name: "Bookmarked: Supply Chain Analytics",
    })
    // The button opens a dialog rather than toggling, so no aria-pressed.
    expect(button).not.toHaveAttribute("aria-pressed")
    expect(button).toHaveAttribute("aria-haspopup", "dialog")
    await user.click(button)
    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onLinkClick).not.toHaveBeenCalled()
  })

  test.each([1, 2, 4] as const)("renders an h%i title", (headingLevel) => {
    const { props } = fullProps({ headingLevel })
    renderWithProviders(<SummaryCard {...props} />)
    expect(
      screen.getByRole("heading", { level: headingLevel }),
    ).toHaveTextContent("Supply Chain Analytics")
  })

  test("layout, frame and surface change styles, not markup", () => {
    const markup = (overrides: Partial<SummaryCardProps>) => {
      const { props } = fullProps(overrides)
      const { view } = renderWithProviders(<SummaryCard {...props} />)
      const card = view.container.querySelector("article")!
      const html = card.innerHTML
        // Styles and the generated ids differ; the elements must not.
        .replace(/ class="[^"]*"/g, "")
        .replace(/ (id|aria-describedby)="[^"]*"/g, "")
      view.unmount()
      return html
    }
    const reference = markup({ layout: "large" })
    expect(markup({ layout: "medium", frame: "none" })).toBe(reference)
    expect(markup({ layout: "row-adaptive", surface: "dark" })).toBe(reference)
  })

  test("row-adaptive cards sit in a size container, so they follow its width", () => {
    const { props } = fullProps({ layout: "row-adaptive", className: "placed" })
    const { view } = renderWithProviders(<SummaryCard {...props} />)
    const container = view.container.firstElementChild!
    expect(container.tagName).toBe("DIV")
    expect(container).toHaveClass("placed")
    expect(
      within(container as HTMLElement).getByRole("article"),
    ).not.toHaveClass("placed")
  })

  test("a date visual is a machine-readable time", () => {
    const { props } = fullProps()
    const { view } = renderWithProviders(<SummaryCard {...props} />)
    expect(view.container.querySelector("time")).toHaveAttribute(
      "datetime",
      "2026-10-27T15:00:00Z",
    )
  })

  test("the skeleton is marked busy", () => {
    renderWithProviders(<SummaryCardSkeleton layout="medium" />)
    expect(screen.getByRole("article")).toHaveAttribute("aria-busy", "true")
  })
})
