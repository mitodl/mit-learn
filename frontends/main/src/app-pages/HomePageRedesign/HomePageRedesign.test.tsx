import React from "react"
import { makeRequest, urls, setMockResponse } from "api/test-utils"
import {
  learningResources as lrFactories,
  newsEvents,
  testimonials,
} from "api/test-utils/factories"
import {
  renderWithProviders,
  screen,
  user,
  waitFor,
  within,
} from "@/test-utils"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import * as routes from "@/common/urls"
import { RECOMMENDER_QUERY_PARAM } from "@/common/urls"
import HomePageFlagGate from "@/app-pages/HomePage/HomePageFlagGate"
import HomePageRedesign from "./HomePageRedesign"
import { FEATURED_COMMON_PARAMS } from "@/app-pages/HomePage/carousels"
import type { FeaturedList } from "api"
import { PATHWAY_LISTS_PARAMS, pathwayResourceIds } from "./featuredLists"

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

const featuredList = (slug: string, resourceIds: number[]): FeaturedList => ({
  slug,
  resource_list_id: 100,
  title: `Featured ${slug}`,
  description: "",
  resource_ids: resourceIds,
})

/**
 * "unfilled": no slot has a list, so the API leaves them all out.
 * "empty": each slot's list has no published items.
 */
type SlotState = "filled" | "unfilled" | "empty"

const setupAPIs = ({
  authenticated = false,
  slots = "filled" as SlotState,
} = {}) => {
  setMockResponse.get(urls.userMe.get(), {
    is_authenticated: authenticated,
  })
  setMockResponse.get(urls.userLists.membershipList(), [])
  setMockResponse.get(urls.learningPaths.membershipList(), [])
  // The current page's featured carousel.
  setMockResponse.get(urls.learningResources.featured(FEATURED_COMMON_PARAMS), {
    count: 0,
    next: null,
    previous: null,
    results: [],
  })
  const news = newsEvents.newsItems({ count: 6 })
  const events = newsEvents.eventItems({ count: 6 })
  setMockResponse.get(
    urls.newsEvents.list({
      feed_type: ["news"],
      limit: 6,
      sortby: "-news_date",
    }),
    news,
  )
  // Both pages' events query.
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
  // Exact URLs, not `stringContaining`: jest-when counts a URL that matches
  // a loose matcher as the same mock, and replaces it.
  setMockResponse.get(
    urls.search.resources({
      limit: 50,
      resource_category: ["Video Short"],
      resource_type: ["video"],
      sortby: "new",
    }),
    { count: 0, next: null, previous: null, results: [] },
  )
  // The Explore, Learn and Earn cards' items, each from its own slot.
  const freeCourse = () =>
    lrFactories.course({ free: true, certification: false })
  const pathways = {
    explore: [
      lrFactories.video({ free: true, license_cc: true }),
      lrFactories.documentResource({
        resource_category: "Open Textbook",
        free: true,
        license_cc: true,
      }),
    ],
    learn: [freeCourse(), freeCourse()],
    earn: [
      lrFactories.course({ free: false, certification: true }),
      lrFactories.program({ free: false, certification: true }),
    ],
    /** A third item in the Learn slot: past the card's two. */
    extra: freeCourse(),
  }
  const ids = (resources: { id: number }[]) => resources.map((r) => r.id)
  const lists =
    slots === "unfilled"
      ? []
      : slots === "empty"
        ? ["earn", "explore", "learn"].map((slug) => featuredList(slug, []))
        : [
            featuredList("earn", ids(pathways.earn)),
            featuredList("explore", ids(pathways.explore)),
            featuredList("learn", ids([...pathways.learn, pathways.extra])),
          ]
  setMockResponse.get(urls.featuredLists.list(PATHWAY_LISTS_PARAMS), {
    count: lists.length,
    next: null,
    previous: null,
    results: lists,
  })
  const resourceIds = pathwayResourceIds(lists)
  if (resourceIds.length) {
    // Mixed up: the cards keep their slots' order, not the response's.
    const results = [
      pathways.earn[1],
      pathways.learn[1],
      pathways.explore[0],
      pathways.earn[0],
      pathways.learn[0],
      pathways.explore[1],
    ]
    setMockResponse.get(
      urls.learningResources.list({ resource_id: resourceIds }),
      {
        count: results.length,
        next: null,
        previous: null,
        results,
      },
    )
  }
  return { news, events, pathways }
}

const flagOn = (on: boolean) =>
  mockedUseFeatureFlag.mockImplementation(
    (flag) => on && flag === FeatureFlags.HomePageRedesign,
  )

describe("HomePageFlagGate", () => {
  test.each([
    { on: true, shown: "Free MIT courses", hidden: "Featured Courses" },
    { on: false, shown: "Featured Courses", hidden: "Free MIT courses" },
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

  test("the hero links to topics and to search, without filter pills", () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    expect(screen.getByRole("link", { name: "Topic" })).toHaveAttribute(
      "href",
      "/topics",
    )
    expect(screen.getByRole("link", { name: "Explore all" })).toHaveAttribute(
      "href",
      routes.SEARCH,
    )
    for (const name of ["Recently Added", "Popular", "Upcoming", "Free"]) {
      expect(screen.queryByRole("link", { name })).not.toBeInTheDocument()
    }
  })

  test("each card features the first two items of its slot, in the slot's order", async () => {
    const { pathways } = setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    const cards = [
      {
        title: "Free learning materials",
        items: pathways.explore,
        link: "Explore learning materials",
        href: routes.SEARCH_LEARNING_MATERIAL,
      },
      {
        title: "Free MIT courses",
        items: pathways.learn,
        link: "Browse free courses",
        href: routes.SEARCH_FREE_COURSE,
      },
      {
        title: "Certificates and credentials",
        items: pathways.earn,
        link: "Browse certificates and credentials",
        href: routes.SEARCH_CERTIFICATE,
      },
    ]
    for (const { title, items, link, href } of cards) {
      const card = screen.getByRole("region", { name: title })
      for (const item of items) {
        expect(
          await within(card).findByRole("link", { name: item.title }),
        ).toHaveAttribute("href", item.learn_url)
      }
      const listItems = within(card).getAllByRole("listitem")
      expect(listItems).toHaveLength(2)
      listItems.forEach((listItem, i) =>
        expect(listItem).toHaveTextContent(items[i].title),
      )
      expect(within(card).getByRole("link", { name: link })).toHaveAttribute(
        "href",
        href,
      )
    }
    expect(
      screen.queryByRole("link", { name: pathways.extra.title }),
    ).not.toBeInTheDocument()
  })

  test.each(["unfilled", "empty"] as const)(
    "with %s slots, the cards feature nothing and fetch no resources",
    async (slots) => {
      setupAPIs({ slots })
      renderWithProviders(<HomePageRedesign />)
      const learn = screen.getByRole("region", { name: "Free MIT courses" })
      expect(
        within(learn).getByRole("link", { name: "Browse free courses" }),
      ).toBeInTheDocument()
      // Once the slots load, the skeletons go and nothing replaces them.
      await waitFor(() =>
        expect(within(learn).queryAllByRole("listitem")).toHaveLength(0),
      )
      expect(
        makeRequest.mock.calls.some(([args]) =>
          args.url.includes("/api/v1/learning_resources/?"),
        ),
      ).toBe(false)
    },
  )

  test("free items show Free and their license; paid ones their certificate", async () => {
    const { pathways } = setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    const explore = screen.getByRole("region", {
      name: "Free learning materials",
    })
    await within(explore).findByRole("link", {
      name: pathways.explore[0].title,
    })
    expect(within(explore).getAllByText("Free")).toHaveLength(2)
    expect(within(explore).getAllByText("Open license")).toHaveLength(2)
    expect(within(explore).getByText("Open Textbook")).toBeInTheDocument()

    const earn = screen.getByRole("region", {
      name: "Certificates and credentials",
    })
    await within(earn).findByRole("link", { name: pathways.earn[0].title })
    expect(within(earn).queryByText("Free")).not.toBeInTheDocument()
  })

  test.each([
    { universalAI: true, shown: true },
    { universalAI: false, shown: false },
  ])(
    "the current page's Universal AI card shows with universal-ai $universalAI",
    ({ universalAI, shown }) => {
      setupAPIs()
      mockedUseFeatureFlag.mockImplementation(
        (flag) =>
          flag === FeatureFlags.HomePageRedesign ||
          (universalAI && flag === FeatureFlags.UniversalAI),
      )
      renderWithProviders(<HomePageRedesign />)
      const heading = screen.queryByRole("heading", { name: "Universal AI" })
      if (shown) {
        expect(heading).toBeInTheDocument()
      } else {
        expect(heading).not.toBeInTheDocument()
      }
    },
  )

  test("AskTIM opens the recommendation bot's drawer", async () => {
    setupAPIs()
    const { location } = renderWithProviders(<HomePageRedesign />)
    expect(screen.queryByTestId("ai-chat-entry-screen")).not.toBeInTheDocument()
    await user.click(screen.getByRole("link", { name: /^Ask\s?TIM$/ }))
    expect(location.current.searchParams.has(RECOMMENDER_QUERY_PARAM)).toBe(
      true,
    )
    expect(
      await screen.findByTestId("ai-chat-entry-screen"),
    ).toBeInTheDocument()
  })

  test("'Our commitment' goes to the OCW unit page", () => {
    setupAPIs()
    renderWithProviders(<HomePageRedesign />)
    expect(
      screen.getByRole("link", { name: "Our commitment" }),
    ).toHaveAttribute("href", "/c/unit/ocw")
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
    // Five of the six fetched.
    expect(eventLinks).toHaveLength(5)
    events.results.slice(0, 5).forEach((item, i) => {
      expect(eventLinks[i]).toHaveAttribute("href", item.url)
    })
  })

  test("an event without a date shows no date tile", async () => {
    const { events } = setupAPIs()
    const [dated, undated] = events.results
    const withoutDate = { ...undated, event_details: undefined }
    setMockResponse.get(
      urls.newsEvents.list({
        feed_type: ["events"],
        limit: 6,
        sortby: "event_date",
      }),
      { ...events, results: [dated, withoutDate] },
    )
    renderWithProviders(<HomePageRedesign />)
    const eventsRegion = await screen.findByRole("region", { name: "Events" })
    const [datedLink, undatedLink] = within(eventsRegion).getAllByRole("link")
    // The tile's month and day come before the label.
    expect(datedLink.textContent).not.toBe(`Event${dated.title}`)
    expect(undatedLink.textContent).toBe(`Event${undated.title}`)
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
        "Personalize Your Journey",
        "Browse by Topic",
        "From Our Community",
        "MIT Stories & Events",
      ]),
    )
  })
})
