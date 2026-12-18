import React from "react"
import invariant from "tiny-invariant"
import { CourseResourceCertificationTypeCodeEnum } from "api"
import { urls, setMockResponse } from "api/test-utils"
import {
  learningResources as lrFactories,
  newsEvents,
  testimonials,
} from "api/test-utils/factories"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import * as routes from "@/common/urls"
import { RECOMMENDER_QUERY_PARAM } from "@/common/urls"
import HomePage from "./HomePage"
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

const setupAPIs = ({
  authenticated = false,
  /** A slot with no list, which the API leaves out. */
  missingSlot = undefined as "explore" | "learn" | "earn" | undefined,
} = {}) => {
  setMockResponse.get(urls.userMe.get(), {
    is_authenticated: authenticated,
  })
  setMockResponse.get(urls.userLists.membershipList(), [])
  setMockResponse.get(urls.learningPaths.membershipList(), [])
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
  const professional = {
    code: CourseResourceCertificationTypeCodeEnum.Professional,
    name: "Professional Certificate",
  }
  const pathways = {
    explore: [
      lrFactories.video({ free: true, license_cc: true }),
      lrFactories.documentResource({
        resource_category: "Open Textbook",
        free: true,
        license_cc: true,
      }),
    ],
    learn: [
      // Free, with a certificate for a fee.
      lrFactories.course({
        free: true,
        certification: true,
        certification_type: {
          code: CourseResourceCertificationTypeCodeEnum.Completion,
          name: "Certificate of Completion",
        },
        resource_prices: [
          { amount: "0", currency: "USD" },
          { amount: "49", currency: "USD" },
        ],
      }),
      // Self-paced.
      lrFactories.course({
        free: true,
        certification: false,
        availability: "anytime",
      }),
    ],
    earn: [
      lrFactories.course({
        free: false,
        certification: true,
        certification_type: professional,
      }),
      lrFactories.program({
        free: false,
        certification: true,
        certification_type: professional,
      }),
    ],
    /** A third item in the Learn slot: past the card's two. */
    extra: freeCourse(),
  }
  const ids = (resources: { id: number }[]) => resources.map((r) => r.id)
  const lists = [
    featuredList("earn", ids(pathways.earn)),
    featuredList("explore", ids(pathways.explore)),
    featuredList("learn", ids([...pathways.learn, pathways.extra])),
  ].filter((list) => list.slug !== missingSlot)
  setMockResponse.get(urls.featuredLists.list(PATHWAY_LISTS_PARAMS), {
    count: lists.length,
    next: null,
    previous: null,
    results: lists,
  })
  const resourceIds = pathwayResourceIds(lists)
  // Mixed up: the cards keep their slots' order, not the response's.
  const results = [
    pathways.earn[1],
    pathways.learn[1],
    pathways.explore[0],
    pathways.earn[0],
    pathways.learn[0],
    pathways.explore[1],
  ].filter((resource) => resourceIds.includes(resource.id))
  setMockResponse.get(
    urls.learningResources.list({ resource_id: resourceIds }),
    { count: results.length, next: null, previous: null, results },
  )
  return { news, events, pathways }
}

const getCard = (id: string) => screen.getByTestId(`pathway-${id}`)

const flagOn = (on: boolean) =>
  mockedUseFeatureFlag.mockImplementation(
    (flag) => on && flag === FeatureFlags.HomePageRedesign,
  )

describe("HomePage", () => {
  beforeEach(() => flagOn(true))

  test("the hero's search goes to the search page", async () => {
    setupAPIs()
    const { location } = renderWithProviders(<HomePage />)
    const searchbox = screen.getByRole("textbox", { name: /search for/i })
    await user.click(searchbox)
    await user.paste("physics")
    await user.type(searchbox, "[Enter]")
    expect(location.current).toEqual(
      expect.objectContaining({ pathname: "/search", search: "?q=physics" }),
    )
  })

  test("the hero links to topics and to search, without filter pills", () => {
    setupAPIs()
    renderWithProviders(<HomePage />)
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
    renderWithProviders(<HomePage />)
    const cards = [
      {
        id: "explore",
        title: "Free learning materials",
        items: pathways.explore,
        link: "Explore learning materials",
        href: routes.EXPLORE,
      },
      {
        id: "learn",
        title: "Free MIT courses",
        items: pathways.learn,
        link: "Browse free courses",
        href: routes.LEARN,
      },
      {
        id: "earn",
        title: "Certificates and credentials",
        items: pathways.earn,
        link: "Browse certificates and credentials",
        href: routes.EARN,
      },
    ]
    for (const { id, title, items, link, href } of cards) {
      const card = getCard(id)
      expect(
        within(card).getByRole("heading", { name: title }),
      ).toBeInTheDocument()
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

  test("a slot the API leaves out features nothing, and the other cards keep their items", async () => {
    const { pathways } = setupAPIs({ missingSlot: "learn" })
    renderWithProviders(<HomePage />)
    // The other cards' items show once the slots and resources have loaded.
    for (const id of ["explore", "earn"] as const) {
      for (const item of pathways[id]) {
        await within(getCard(id)).findByRole("link", { name: item.title })
      }
    }
    const learn = getCard("learn")
    expect(within(learn).queryAllByRole("listitem")).toHaveLength(0)
    expect(
      within(learn).getByRole("link", { name: "Browse free courses" }),
    ).toHaveAttribute("href", routes.LEARN)
  })

  test("items show their price, certificate and start as resource cards do", async () => {
    const { pathways } = setupAPIs()
    renderWithProviders(<HomePage />)
    const explore = getCard("explore")
    await within(explore).findByRole("link", {
      name: pathways.explore[0].title,
    })
    expect(within(explore).getAllByText("Free")).toHaveLength(2)
    expect(within(explore).getAllByText("Open license")).toHaveLength(2)
    expect(within(explore).getByText("Open Textbook")).toBeInTheDocument()

    const learn = getCard("learn")
    await within(learn).findByRole("link", { name: pathways.learn[0].title })
    expect(within(learn).getAllByText("Free")).toHaveLength(2)
    // A free course's paid certificate, with its price.
    expect(within(learn).getByText("Certificate: $49")).toBeInTheDocument()
    // A self-paced course. The compact card hides the "Starts" label visually
    // but keeps it for assistive technology. Scoped to that course's card:
    // the other course may have a start date, and so a "Starts:" of its own.
    const selfPaced = within(learn)
      .getByRole("link", { name: pathways.learn[1].title })
      .closest("article")
    invariant(selfPaced instanceof HTMLElement)
    expect(
      within(selfPaced).getByText("Starts:").parentElement,
    ).toHaveTextContent("Starts:Anytime")

    const earn = getCard("earn")
    await within(earn).findByRole("link", { name: pathways.earn[0].title })
    expect(within(earn).queryByText("Free")).not.toBeInTheDocument()
    expect(within(earn).getAllByText("Professional Certificate")).toHaveLength(
      2,
    )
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
      renderWithProviders(<HomePage />)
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
    const { location } = renderWithProviders(<HomePage />)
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
    renderWithProviders(<HomePage />)
    expect(
      screen.getByRole("link", { name: "Our commitment" }),
    ).toHaveAttribute("href", "/c/unit/ocw")
  })

  test("Stories & Events lists the stories and events", async () => {
    const { news, events } = setupAPIs()
    renderWithProviders(<HomePage />)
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
    renderWithProviders(<HomePage />)
    const eventsRegion = await screen.findByRole("region", { name: "Events" })
    const [datedLink, undatedLink] = within(eventsRegion).getAllByRole("link")
    // The tile's month and day come before the label.
    expect(datedLink.textContent).not.toBe(`Event${dated.title}`)
    expect(undatedLink.textContent).toBe(`Event${undated.title}`)
  })

  test("signed-out visitors get the redesign's Personalize copy", async () => {
    setupAPIs()
    renderWithProviders(<HomePage />)
    await screen.findByText(/Fill out a free profile to get started\./)
  })

  test("the page's headings", async () => {
    setupAPIs()
    renderWithProviders(<HomePage />)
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
