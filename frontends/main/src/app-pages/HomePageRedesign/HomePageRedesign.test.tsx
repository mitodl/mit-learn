import React from "react"
import { urls, setMockResponse } from "api/test-utils"
import { newsEvents, testimonials } from "api/test-utils/factories"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import * as routes from "@/common/urls"
import HomePageFlagGate from "@/app-pages/HomePage/HomePageFlagGate"
import HomePageRedesign from "./HomePageRedesign"
import { PLACEHOLDER_HREF } from "./links"

jest.mock("@/common/useFeatureFlag")
jest.mock("@/common/analytics/posthog", () => ({
  capturePostHog: jest.fn(),
  initPostHog: jest.fn(),
}))
jest.mock("ol-components/CarouselV2", () => ({
  CarouselV2: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}))
const mockedUseFeatureFlag = jest.mocked(useFeatureFlag)

const setupAPIs = ({ authenticated = false } = {}) => {
  setMockResponse.get(urls.userMe.get(), {
    is_authenticated: authenticated,
  })
  setMockResponse.get(urls.userLists.membershipList(), [])
  setMockResponse.get(urls.learningPaths.membershipList(), [])
  setMockResponse.get(
    expect.stringContaining(urls.learningResources.featured()),
    { count: 0, next: null, previous: null, results: [] },
  )
  const news = newsEvents.newsItems({ count: 6 })
  const events = newsEvents.eventItems({ count: 5 })
  setMockResponse.get(
    urls.newsEvents.list({
      feed_type: ["news"],
      limit: 6,
      sortby: "-news_date",
    }),
    news,
  )
  setMockResponse.get(
    urls.newsEvents.list({
      feed_type: ["events"],
      limit: 5,
      sortby: "event_date",
    }),
    events,
  )
  // The current page's events query.
  setMockResponse.get(
    urls.newsEvents.list({
      feed_type: ["events"],
      limit: 6,
      sortby: "event_date",
    }),
    events,
  )
  setMockResponse.get(urls.topics.list({ is_toplevel: true }), {
    results: [],
  })
  setMockResponse.get(
    expect.stringContaining(urls.testimonials.list({})),
    testimonials.testimonials({ count: 3 }),
  )
  setMockResponse.get(expect.stringContaining(urls.search.resources()), {
    count: 0,
    next: null,
    previous: null,
    results: [],
  })
  return { news, events }
}

const flagOn = (on: boolean) =>
  mockedUseFeatureFlag.mockImplementation(
    (flag) => on && flag === FeatureFlags.HomePageRedesign,
  )

describe("HomePageFlagGate", () => {
  test.each([
    { on: true, shown: "Universal Learning", hidden: "Featured Courses" },
    { on: false, shown: "Featured Courses", hidden: "Universal Learning" },
  ])(
    "home-page-redesign $on shows $shown, not $hidden",
    async ({ on, shown, hidden }) => {
      setupAPIs()
      flagOn(on)
      renderWithProviders(<HomePageFlagGate heroImageIndex={1} />)
      await screen.findByRole("heading", { name: shown })
      expect(
        screen.queryByRole("heading", { name: hidden }),
      ).not.toBeInTheDocument()
    },
  )
})

describe("HomePageRedesign", () => {
  beforeEach(() => flagOn(true))

  test("the hero's search goes to the search page", async () => {
    setupAPIs()
    const { location } = renderWithProviders(<HomePageRedesign />)
    const searchbox = screen.getByRole("searchbox", { name: /search for/i })
    await user.click(searchbox)
    await user.paste("physics")
    await user.type(searchbox, "[Enter]")
    expect(location.current).toEqual(
      expect.objectContaining({ pathname: "/search", search: "?q=physics" }),
    )
  })

  test("the hero links to topics and the search filters", () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    const expected = [
      { name: "Topic", href: "/topics" },
      { name: "Recently Added", href: routes.SEARCH_NEW },
      { name: "Popular", href: routes.SEARCH_POPULAR },
      { name: "Upcoming", href: routes.SEARCH_UPCOMING },
      { name: "Free", href: routes.SEARCH_FREE },
      { name: "With Certificate", href: routes.SEARCH_CERTIFICATE },
      { name: "Explore All", href: routes.SEARCH },
    ]
    expected.forEach(({ name, href }) => {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", href)
    })
  })

  test("Explore, Learn and Earn each feature two items and link to search", () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    const cards = [
      {
        title: "Free learning materials",
        link: "Explore learning materials",
        href: routes.SEARCH_LEARNING_MATERIAL,
      },
      {
        title: "Free MIT courses",
        link: "Browse free courses",
        href: routes.SEARCH_FREE_COURSE,
      },
      {
        title: "Certificates and credentials",
        link: "Browse certificates and credentials",
        href: routes.SEARCH_CERTIFICATE,
      },
    ]
    cards.forEach(({ title, link, href }) => {
      const card = screen.getByRole("region", { name: title })
      expect(within(card).getAllByRole("listitem")).toHaveLength(2)
      expect(within(card).getByRole("link", { name: link })).toHaveAttribute(
        "href",
        href,
      )
    })
  })

  test("AskTIM and 'Our commitment' have no destination yet", () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    expect(screen.getByRole("link", { name: /^Ask\s?TIM$/ })).toHaveAttribute(
      "href",
      PLACEHOLDER_HREF,
    )
    expect(
      screen.getByRole("link", { name: "Our commitment" }),
    ).toHaveAttribute("href", PLACEHOLDER_HREF)
  })

  test("Stories & Events lists the stories and events", async () => {
    const { news, events } = setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    const stories = await screen.findByRole("region", { name: "Stories" })
    const storyLinks = within(stories).getAllByRole("link")
    // Six stories, then "See all stories".
    expect(storyLinks).toHaveLength(7)
    news.results.forEach((item, i) => {
      expect(storyLinks[i]).toHaveAttribute("href", item.url)
      expect(storyLinks[i]).toHaveTextContent(item.title)
    })
    expect(
      within(stories).getByRole("link", { name: "See all stories" }),
    ).toHaveAttribute("href", "/news")

    const eventsRegion = screen.getByRole("region", { name: "Events" })
    const eventLinks = within(eventsRegion).getAllByRole("link")
    expect(eventLinks).toHaveLength(events.results.length)
    events.results.forEach((item, i) => {
      expect(eventLinks[i]).toHaveAttribute("href", item.url)
    })
  })

  test("signed-out visitors get the redesign's Personalize copy", async () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    await screen.findByText(/Fill out a free profile to get started\./)
  })

  test("the page's headings", async () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    await screen.findByRole("heading", { name: "MIT Stories & Events" })
    expect(
      screen.getByRole("heading", { level: 1, name: "Learn with MIT" }),
    ).toBeInTheDocument()
    const h2s = screen
      .getAllByRole("heading", { level: 2 })
      .map((h) => h.textContent)
    expect(h2s).toEqual(
      expect.arrayContaining([
        "Free learning materials",
        "Free MIT courses",
        "Certificates and credentials",
        "Universal Learning",
        "Personalize Your Journey",
        "Browse by Topic",
        "From Our Community",
        "MIT Stories & Events",
      ]),
    )
  })
})
