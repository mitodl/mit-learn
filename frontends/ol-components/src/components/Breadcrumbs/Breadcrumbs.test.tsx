import React from "react"
import { screen, within } from "@testing-library/react"
import { Breadcrumbs } from "./Breadcrumbs"
import { renderWithTheme } from "../../test-utils"

describe("Breadcrumbs", () => {
  test.each([
    { ancestors: [{ href: "/home", label: "Home" }] },
    {
      ancestors: [
        { href: "/home", label: "Home" },
        { href: "/parent", label: "Parent" },
      ],
    },
    {
      ancestors: [
        { href: "/home", label: "Home" },
        { href: "/parent", label: "Grandparent" },
        { href: "/grandparent", label: "Parent" },
      ],
    },
  ])(
    "renders a breadcrumb nav with an ordered list of $ancestors.length ancestor(s) and the current page",
    ({ ancestors }) => {
      renderWithTheme(
        <Breadcrumbs variant="light" ancestors={ancestors} current="Current" />,
      )
      const nav = screen.getByRole("navigation", { name: "Breadcrumb" })
      const list = within(nav).getByRole("list")
      expect(list.tagName).toBe("OL")

      const items = within(list).getAllByRole("listitem")
      expect(items).toHaveLength(ancestors.length + 1)
      ancestors.forEach(({ href, label }, index) => {
        expect(
          within(items[index]).getByRole("link", { name: label }),
        ).toHaveAttribute("href", href)
      })

      const separators = screen.getAllByTestId("breadcrumb-separator")
      expect(separators).toHaveLength(ancestors.length)
      separators.forEach((separator) => {
        expect(separator).toHaveAttribute("aria-hidden", "true")
      })

      const current = within(items[ancestors.length]).getByText("Current")
      expect(current).toHaveAttribute("aria-current", "page")
      expect(within(nav).getAllByRole("link")).toHaveLength(ancestors.length)
    },
  )

  test("marks the current page link with aria-current when currentHref is set", () => {
    renderWithTheme(
      <Breadcrumbs
        variant="dark"
        ancestors={[{ href: "/home", label: "Home" }]}
        current="Current"
        currentHref="/current"
      />,
    )
    const current = screen.getByRole("link", { name: "Current" })
    expect(current).toHaveAttribute("href", "/current")
    expect(current).toHaveAttribute("aria-current", "page")
    expect(screen.getByRole("link", { name: "Home" })).not.toHaveAttribute(
      "aria-current",
    )
  })

  test.each([undefined, null, ""])(
    "omits the current page item while current is %p",
    (current) => {
      renderWithTheme(
        <Breadcrumbs
          variant="light"
          ancestors={[{ href: "/home", label: "Home" }]}
          current={current}
          currentHref="/current"
        />,
      )
      expect(screen.getAllByRole("listitem")).toHaveLength(1)
    },
  )
})
