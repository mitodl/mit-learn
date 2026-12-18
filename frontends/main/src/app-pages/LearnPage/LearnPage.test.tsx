import React from "react"
import { setMockResponse, urls } from "api/test-utils"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import { ABOUT, EARN, RECOMMENDER_QUERY_PARAM, SUPPORT } from "@/common/urls"
import LearnPage from "./LearnPage"
import { ONLINE_COURSES, SELF_STUDY_COURSES } from "./links"

jest.mock("@/common/analytics/posthog", () => ({
  capturePostHog: jest.fn(),
  initPostHog: jest.fn(),
}))

const setup = () => {
  setMockResponse.get(urls.userMe.get(), { is_authenticated: false })
  return renderWithProviders(<LearnPage />)
}

describe("LearnPage", () => {
  afterEach(() => {
    jest.useRealTimers()
  })

  test("the hero's search stays within free courses", async () => {
    const { location } = setup()
    screen.getByRole("heading", {
      level: 1,
      name: "MIT courses. Free to learn",
    })
    const searchbox = screen.getByRole("textbox", { name: /search for/i })
    await user.click(searchbox)
    await user.paste("physics")
    await user.type(searchbox, "[Enter]")
    expect(location.current.pathname).toBe("/search")
    expect(Object.fromEntries(location.current.searchParams)).toEqual({
      resource_type_group: "course",
      free: "true",
      q: "physics",
    })
  })

  test("an empty search goes to all free courses", async () => {
    const { location } = setup()
    await user.click(screen.getByRole("button", { name: /search/i }))
    expect(Object.fromEntries(location.current.searchParams)).toEqual({
      resource_type_group: "course",
      free: "true",
    })
  })

  test("the topic pills search free courses on that topic", () => {
    setup()
    const href = screen
      .getByRole("link", { name: "Economics" })
      .getAttribute("href")
    const params = new URL(href!, "http://test").searchParams
    expect(Object.fromEntries(params)).toEqual({
      resource_type_group: "course",
      free: "true",
      topic: "Economics",
    })
    expect(screen.getByRole("link", { name: "All Topics" })).toHaveAttribute(
      "href",
      "/topics",
    )
  })

  test("AskTIM opens the recommendation bot's drawer", async () => {
    const { location } = setup()
    await user.click(screen.getByRole("link", { name: /^Ask\s?TIM$/ }))
    expect(location.current.searchParams.has(RECOMMENDER_QUERY_PARAM)).toBe(
      true,
    )
    expect(
      await screen.findByTestId("ai-chat-entry-screen"),
    ).toBeInTheDocument()
  })

  test("the open-education strip counts its years and links to About and Support", () => {
    jest.useFakeTimers({ now: new Date("2027-06-01T12:00:00Z") })
    setup()
    const strip = screen.getByRole("complementary", {
      name: "Open education at MIT",
    })
    within(strip).getByText("26 years")
    within(strip).getByText(/since 2001/)
    within(strip).getByText("2,700+")
    expect(
      within(strip).getByRole("link", {
        name: "Our commitment to open learning",
      }),
    ).toHaveAttribute("href", ABOUT)
    expect(
      within(strip).getByRole("link", { name: "Support our mission" }),
    ).toHaveAttribute("href", SUPPORT)
  })

  test("the two ways to study link to their searches", () => {
    setup()
    expect(
      screen.getByRole("link", { name: "Browse self-study courses" }),
    ).toHaveAttribute("href", SELF_STUDY_COURSES)
    expect(
      screen.getByRole("link", { name: "Browse online courses" }),
    ).toHaveAttribute("href", ONLINE_COURSES)
  })

  test("the comparison button shows and hides the comparison table", async () => {
    setup()
    const toggle = screen.getByRole("button", { name: "Compare study options" })
    expect(toggle).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByRole("table")).not.toBeInTheDocument()

    await user.click(toggle)
    expect(toggle).toHaveAccessibleName("Hide comparison")
    expect(toggle).toHaveAttribute("aria-expanded", "true")
    const table = screen.getByRole("table", {
      name: "Self-study and online courses compared",
    })
    expect(toggle).toHaveAttribute(
      "aria-controls",
      table.parentElement!.getAttribute("id"),
    )
    const pace = within(table).getByRole("row", { name: /^Pace/ })
    expect(
      within(pace)
        .getAllByRole("cell")
        .map((cell) => cell.textContent),
    ).toEqual(["Your own", "Self-paced or scheduled"])

    await user.click(toggle)
    expect(toggle).toHaveAccessibleName("Compare study options")
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
  })

  test("the Earn banner links to credentials", () => {
    setup()
    screen.getByRole("heading", {
      level: 2,
      name: "Interested in Earning a Credential?",
    })
    expect(
      screen.getByRole("link", { name: "Browse credentials" }),
    ).toHaveAttribute("href", EARN)
  })
})
