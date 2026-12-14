import { screen } from "@testing-library/react"
import user from "@testing-library/user-event"
import { ListCardCondensed } from "./ListCardCondensed"
import React from "react"
import { renderWithTheme } from "../../test-utils"

describe("ListCardCondensed", () => {
  test.each([
    { forwardClicksToLink: true, draggable: false, finalHref: "#woof" },
    { forwardClicksToLink: false, draggable: false, finalHref: "" },
    { forwardClicksToLink: true, draggable: true, finalHref: "" },
  ])(
    "The whole card is clickable as a link if forwardClicksToLink ($forwardClicksToLink) and not draggable ($draggable)",
    async ({ forwardClicksToLink, draggable, finalHref }) => {
      const href = "#woof"
      renderWithTheme(
        <ListCardCondensed
          forwardClicksToLink={forwardClicksToLink}
          draggable={draggable}
        >
          <ListCardCondensed.Title href={href}>Title</ListCardCondensed.Title>
          <ListCardCondensed.Info>Info</ListCardCondensed.Info>
          <ListCardCondensed.Footer>Footer</ListCardCondensed.Footer>
          <ListCardCondensed.Actions>Actions</ListCardCondensed.Actions>
        </ListCardCondensed>,
      )

      await user.click(screen.getByText("Info"))
      expect(window.location.hash).toBe(finalHref)
    },
  )

  test.each([
    { forwardClicksToLink: true, finalHref: "#meow" },
    { forwardClicksToLink: false, finalHref: "" },
  ])(
    "The whole card is clickable as a link when using Content, except buttons and links",
    async ({ forwardClicksToLink, finalHref }) => {
      const onClick = jest.fn()
      const href = "#meow"
      renderWithTheme(
        <ListCardCondensed forwardClicksToLink={forwardClicksToLink}>
          <ListCardCondensed.Content>
            <div>Hello!</div>
            <button onClick={onClick}>Button</button>
            <a data-card-link="true" href={href}>
              Link
            </a>
          </ListCardCondensed.Content>
        </ListCardCondensed>,
      )
      const button = screen.getByRole("button", { name: "Button" })
      await user.click(button)
      expect(onClick).toHaveBeenCalled()
      expect(window.location.hash).toBe("")

      await user.click(screen.getByText("Hello!"))
      expect(window.location.hash).toBe(finalHref)
    },
  )

  test("Clicks on interactive elements are not forwarded", async () => {
    const btnOnClick = jest.fn()
    const divOnClick = jest.fn()
    renderWithTheme(
      <ListCardCondensed forwardClicksToLink>
        <ListCardCondensed.Title href="#one">Title</ListCardCondensed.Title>
        <ListCardCondensed.Info>Info</ListCardCondensed.Info>
        <ListCardCondensed.Footer>
          <button onClick={btnOnClick}>Button</button>
          <a href="#two">Link Two</a>
          {/*
          eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
          */}
          <div data-card-action onClick={divOnClick}>
            Interactive Div
          </div>
        </ListCardCondensed.Footer>
      </ListCardCondensed>,
    )
    const button = screen.getByRole("button", { name: "Button" })
    screen.getByRole("link", { name: "Title" })
    const link2 = screen.getByRole("link", { name: "Link Two" })
    const div = screen.getByText("Interactive Div")
    await user.click(button)
    expect(btnOnClick).toHaveBeenCalled()
    expect(window.location.hash).toBe("")
    await user.click(link2)
    expect(window.location.hash).toBe("#two")
    await user.click(div)
    expect(divOnClick).toHaveBeenCalled()
    expect(window.location.hash).toBe("#two")
  })

  test("Card title has heading role and aria-level set for screen reader navigation", async () => {
    renderWithTheme(
      <ListCardCondensed>
        <ListCardCondensed.Title role="heading" aria-level={2}>
          Title
        </ListCardCondensed.Title>
      </ListCardCondensed>,
    )
    const titleHeading = screen.getByRole("heading", {
      name: "Title",
    })
    expect(titleHeading.getAttribute("aria-level")).toBe("2")
  })
})
