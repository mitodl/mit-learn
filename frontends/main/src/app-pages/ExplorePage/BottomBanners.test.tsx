import React from "react"
import { renderWithProviders, screen, within } from "@/test-utils"
import { ABOUT, SEARCH_FREE_COURSE } from "@/common/urls"
import BottomBanners from "./BottomBanners"

describe("BottomBanners", () => {
  test("the educators banner links to OCW's teaching resources and citation terms", () => {
    renderWithProviders(<BottomBanners />)
    const section = screen.getByRole("region", {
      name: "Bring MIT into your classroom",
    })
    expect(within(section).getByText("For educators")).toBeInTheDocument()

    const browse = within(section).getByRole("link", {
      name: "Browse teaching resources",
    })
    const url = new URL(browse.getAttribute("href") ?? "", "http://test.learn")
    expect(url.pathname).toBe("/search")
    expect(url.searchParams.get("offered_by")).toBe("ocw")
    expect(url.searchParams.get("resource_type_group")).toBe(
      "learning_material",
    )

    expect(
      within(section).getByRole("link", {
        name: "How to cite MIT open educational resources",
      }),
    ).toHaveAttribute(
      "href",
      "https://ocw.mit.edu/pages/privacy-and-terms-of-use/",
    )
  })

  test("the commitment banner links to About and free courses", () => {
    renderWithProviders(<BottomBanners />)
    const section = screen.getByRole("region", {
      name: "MIT knowledge, open to the world",
    })
    expect(
      within(section).getByText(
        "Continuing the open education mission of MIT OpenCourseWare and MITx",
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole("link", { name: "Our commitment" }),
    ).toHaveAttribute("href", ABOUT)
    expect(
      within(section).getByRole("link", {
        name: /Ready to study a topic in depth\?\s*Find a free MIT course/,
      }),
    ).toHaveAttribute("href", SEARCH_FREE_COURSE)
  })
})
