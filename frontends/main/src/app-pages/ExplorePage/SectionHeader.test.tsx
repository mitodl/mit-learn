import React from "react"
import { renderWithProviders, screen } from "@/test-utils"
import SectionHeader from "./SectionHeader"

describe("SectionHeader", () => {
  test("renders the title as an h2 with the given id", () => {
    renderWithProviders(<SectionHeader id="watch-title" title="Watch" />)
    const heading = screen.getByRole("heading", { level: 2, name: "Watch" })
    expect(heading).toHaveAttribute("id", "watch-title")
  })

  test("renders the subtitle only when given", () => {
    const { view } = renderWithProviders(<SectionHeader id="t" title="Watch" />)
    expect(screen.queryByText("Lectures and talks")).not.toBeInTheDocument()

    view.rerender(
      <SectionHeader id="t" title="Watch" subtitle="Lectures and talks" />,
    )
    expect(screen.getByText("Lectures and talks")).toBeInTheDocument()
  })

  test("renders the call to action as a link only when given", () => {
    const { view } = renderWithProviders(<SectionHeader id="t" title="Watch" />)
    expect(screen.queryByRole("link")).not.toBeInTheDocument()

    view.rerender(
      <SectionHeader
        id="t"
        title="Watch"
        cta={{ label: "Browse videos", href: "/search?resource_type=video" }}
      />,
    )
    expect(screen.getByRole("link", { name: "Browse videos" })).toHaveAttribute(
      "href",
      "/search?resource_type=video",
    )
  })

  test("doesn't pass the dark prop to the DOM", () => {
    renderWithProviders(
      <SectionHeader id="t" title="Read" subtitle="Readings" dark />,
    )
    expect(screen.getByRole("heading", { name: "Read" })).not.toHaveAttribute(
      "dark",
    )
    expect(screen.getByText("Readings")).not.toHaveAttribute("dark")
  })
})
