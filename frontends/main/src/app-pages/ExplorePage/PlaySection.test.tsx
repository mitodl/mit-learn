import React from "react"
import { renderWithProviders, screen, within } from "@/test-utils"
import PlaySection from "./PlaySection"

describe("PlaySection", () => {
  test("is a section labelled by its title", () => {
    renderWithProviders(<PlaySection />)
    const section = screen.getByRole("region", { name: "Play" })
    expect(
      within(section).getByRole("heading", { level: 2, name: "Play" }),
    ).toBeInTheDocument()
    expect(within(section).getByText("Games and puzzles")).toBeInTheDocument()
  })

  test.each([
    {
      title: "Arithmix",
      href: "/games/arithmix",
      eyebrow: "Mathematics game",
      subtitle: "Arrange the numbers. Hit the target.",
    },
    {
      title: "HackSnack",
      href: "/games/hacksnack",
      eyebrow: "Word & logic puzzles",
      subtitle: "Three clues. One hidden code. Can you crack it?",
    },
  ])("links to $title", ({ title, href, eyebrow, subtitle }) => {
    renderWithProviders(<PlaySection />)
    const section = screen.getByRole("region", { name: "Play" })
    const heading = within(section).getByRole("heading", {
      level: 3,
      name: title,
    })
    expect(within(heading).getByRole("link")).toHaveAttribute("href", href)
    const card = heading.closest("article")
    expect(card).toHaveTextContent(eyebrow)
    expect(card).toHaveTextContent(subtitle)
  })

  test("shows the two games in a list", () => {
    renderWithProviders(<PlaySection />)
    const section = screen.getByRole("region", { name: "Play" })
    expect(within(section).getAllByRole("listitem")).toHaveLength(2)
  })
})
