import React from "react"
import { render, screen } from "@testing-library/react"
import UnstyledRawHTML from "./UnstyledRawHTML"

test("allows mailto: links to keep their href", () => {
  render(<UnstyledRawHTML html='<a href="mailto:learn@mit.edu">Email us</a>' />)
  const link = screen.getByRole("link", { name: "Email us" })
  expect(link).toHaveAttribute("href", "mailto:learn@mit.edu")
})

test("strips disallowed URI schemes like javascript:", () => {
  render(<UnstyledRawHTML html='<a href="javascript:alert(1)">Click</a>' />)
  const link = screen.getByText("Click")
  expect(link).not.toHaveAttribute("href")
})

/**
 * Loads UnstyledRawHTML with another NEXT_PUBLIC_ORIGIN, which is read when the
 * module loads. Needed for same-origin links: jest's origin is http, and the
 * sanitizer removes http hrefs.
 */
const loadWithOrigin = (origin: string): typeof UnstyledRawHTML => {
  const original = process.env.NEXT_PUBLIC_ORIGIN
  process.env.NEXT_PUBLIC_ORIGIN = origin
  let component: typeof UnstyledRawHTML
  try {
    jest.isolateModules(() => {
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      component = require("./UnstyledRawHTML").default
    })
  } finally {
    process.env.NEXT_PUBLIC_ORIGIN = original
  }
  return component!
}

test("opens external links in a new tab and tells screen readers so", () => {
  render(<UnstyledRawHTML html='<a href="https://ocw.mit.edu">OCW</a>' />)
  const link = screen.getByRole("link", { name: "OCW (opens in a new tab)" })
  expect(link).toHaveAttribute("target", "_blank")
})

test("keeps the new-tab text off screen", () => {
  render(<UnstyledRawHTML html='<a href="https://ocw.mit.edu">OCW</a>' />)
  // MITLearnGlobalStyles hides .raw-html .visually-hidden.
  expect(screen.getByText("(opens in a new tab)")).toHaveClass(
    "visually-hidden",
  )
})

test("keeps an image link's alt text in its name", () => {
  render(
    <UnstyledRawHTML html='<a href="https://ocw.mit.edu"><img alt="OCW logo" src="https://ocw.mit.edu/logo.png"></a>' />,
  )
  expect(
    screen.getByRole("link", { name: "OCW logo (opens in a new tab)" }),
  ).toHaveAttribute("target", "_blank")
})

test("adds no target or new-tab text to links on Learn's own origin", () => {
  const SameOriginRawHTML = loadWithOrigin("https://learn.test")
  render(
    <SameOriginRawHTML html='<a href="https://learn.test/search">Search</a>' />,
  )
  const link = screen.getByRole("link", { name: "Search" })
  expect(link).not.toHaveAttribute("target")
})

test.each(["mailto:learn@mit.edu", "MAILTO:learn@mit.edu"])(
  "adds no target or new-tab text to the email link %s",
  (href) => {
    // An email link opens the email app, not a page in a new tab.
    render(<UnstyledRawHTML html={`<a href="${href}">Email us</a>`} />)
    const link = screen.getByRole("link", { name: "Email us" })
    expect(link).not.toHaveAttribute("target")
  },
)

test("leaves anchors without an href alone", () => {
  render(<UnstyledRawHTML html='<a name="faq-top">Top</a>' />)
  const anchor = screen.getByText("Top")
  expect(anchor).toHaveAttribute("name", "faq-top")
  expect(anchor).not.toHaveAttribute("target")
})

test("keeps markup in attribute values inert when adding link targets", () => {
  // jest's jsdom, like older browsers, leaves "<" and ">" raw inside attribute
  // values when serializing, so editing the serialized string could turn the
  // rest of this title into markup.
  render(
    <UnstyledRawHTML html='<a href="https://ocw.mit.edu" title="x> <img src=x onerror=alert(1)>">OCW</a>' />,
  )
  const raw = screen.getByTestId("raw")
  expect(raw.querySelector("[onerror]")).toBeNull()
  expect(
    screen.getByRole("link", { name: "OCW (opens in a new tab)" }),
  ).toHaveAttribute("target", "_blank")
})

test("renders nothing when sanitizing removes the whole document", () => {
  render(<UnstyledRawHTML html="<frameset><frame></frameset>After" />)
  expect(screen.getByTestId("raw")).toBeEmptyDOMElement()
})
