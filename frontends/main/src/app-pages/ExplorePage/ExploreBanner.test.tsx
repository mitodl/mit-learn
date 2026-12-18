import React from "react"
import { renderWithProviders, screen } from "@/test-utils"
import { RECOMMENDER_QUERY_PARAM } from "@/common/urls"
import ExploreBanner from "./ExploreBanner"

describe("ExploreBanner", () => {
  test("shows the page's title and lead", () => {
    renderWithProviders(<ExploreBanner />)
    expect(
      screen.getByRole("heading", { level: 1, name: "Follow your curiosity" }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        "Explore MIT teaching and research through videos, readings, podcasts, and more.",
      ),
    ).toBeInTheDocument()
  })

  test("has a search box", () => {
    renderWithProviders(<ExploreBanner />)
    expect(
      screen.getByPlaceholderText("What are you curious about?"),
    ).toBeInTheDocument()
  })

  test("AskTIM opens the recommendation bot", () => {
    renderWithProviders(<ExploreBanner />)
    expect(screen.getByRole("link", { name: /Ask\s*TIM/ })).toHaveAttribute(
      "href",
      `?${RECOMMENDER_QUERY_PARAM}`,
    )
  })
})
