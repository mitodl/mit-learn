import React from "react"
import ResourceCarousel from "./ResourceCarousel"
import type { ResourceCarouselProps } from "./ResourceCarousel"
import {
  act,
  expectLastProps,
  fireEvent,
  renderWithProviders,
  screen,
  user,
  waitFor,
} from "@/test-utils"
import { factories, setMockResponse, makeRequest, urls } from "api/test-utils"
import { ResourceCardView } from "@/page-components/ResourceCardView/ResourceCardView"
import { ControlledPromise, allowConsoleErrors } from "ol-test-utilities"
import invariant from "tiny-invariant"
import { PostHogEvents } from "@/common/constants"
import { capturePostHog } from "@/common/analytics/posthog"

jest.mock("@/common/analytics/posthog", () => ({
  capturePostHog: jest.fn(),
  initPostHog: jest.fn(),
}))
const mockCapturePostHog = jest.mocked(capturePostHog)

jest.mock("@/page-components/ResourceCardView/ResourceCardView", () => {
  const actual = jest.requireActual(
    "@/page-components/ResourceCardView/ResourceCardView",
  )
  return {
    ...actual,
    ResourceCardView: jest.fn(actual.ResourceCardView),
  }
})

describe("ResourceCarousel", () => {
  const setupApis = ({
    count = 3,
    autoResolve = true,
  }: { count?: number; autoResolve?: boolean } = {}) => {
    const resources = {
      search: factories.learningResources.resources({ count }),
      list: factories.learningResources.resources({ count }),
    }
    setMockResponse.get(urls.userMe.get(), { is_authenticated: true })
    setMockResponse.get(urls.userLists.membershipList(), [])
    setMockResponse.get(urls.learningPaths.membershipList(), [])

    const searchResponse = new ControlledPromise()
    const listResponse = new ControlledPromise()
    setMockResponse.get(
      expect.stringContaining(urls.search.resources()),
      searchResponse,
    )
    setMockResponse.get(
      expect.stringContaining(urls.learningResources.list()),
      listResponse,
    )
    const resolve = () => {
      searchResponse.resolve(resources.search)
      listResponse.resolve(resources.list)
    }
    if (autoResolve) {
      resolve()
    }
    return { resources, resolve, searchResponse }
  }

  const TWO_TABS: ResourceCarouselProps["config"] = [
    {
      label: "Resources",
      data: { type: "resources", params: {} },
      size: "small",
    },
    {
      label: "Search",
      data: { type: "lr_search", params: {} },
      size: "small",
    },
  ]
  const searchRequested = () =>
    makeRequest.mock.calls.some(([args]) =>
      args.url.includes(urls.search.resources()),
    )

  it("Shows loading state then renders results from the correct endpoint with expected props", async () => {
    const config: ResourceCarouselProps["config"] = [
      {
        label: "Resources",
        data: {
          type: "resources",
          params: { resource_type: ["video", "podcast"] },
        },
        size: "small",
      },
      {
        label: "Search",
        data: {
          type: "lr_search",
          params: { professional: true },
        },
        size: "small",
      },
    ]

    const { resources } = setupApis({ autoResolve: true })

    renderWithProviders(
      <ResourceCarousel
        titleComponent="h1"
        title="My Carousel"
        config={config}
      />,
    )

    const tabs = await screen.findAllByRole("tab")

    expect(tabs).toHaveLength(2)
    expect(tabs[0]).toHaveTextContent("Resources")
    expect(tabs[1]).toHaveTextContent("Search")

    await screen.findByText(resources.list.results[0].title)
    await screen.findByText(resources.list.results[1].title)
    await screen.findByText(resources.list.results[2].title)
    expectLastProps(jest.mocked(ResourceCardView), { size: "small" })
    expect(searchRequested()).toBe(false)

    // fireEvent, not user.click: user.click hovers and focuses the tab before
    // clicking, and either one prefetches it, so the tab would load without
    // exercising selection. `skipHover` doesn't help; the focus still happens.
    fireEvent.click(tabs[1])
    await screen.findByText(resources.search.results[0].title)
    await screen.findByText(resources.search.results[1].title)
    await screen.findByText(resources.search.results[2].title)
    expectLastProps(jest.mocked(ResourceCardView), { size: "small" })
  })

  it("Keeps the selected tab's button when its data comes back empty", async () => {
    const { resources } = setupApis()
    setMockResponse.get(expect.stringContaining(urls.search.resources()), {
      ...resources.search,
      count: 0,
      results: [],
    })
    const { queryClient } = renderWithProviders(
      <ResourceCarousel title="My Carousel" config={TWO_TABS} />,
    )

    await screen.findByText(resources.list.results[0].title)
    fireEvent.click(screen.getByRole("tab", { name: "Search" }))
    await waitFor(() => expect(searchRequested()).toBe(true))
    await waitFor(() => expect(queryClient.isFetching()).toBe(0))
    expect(screen.getByRole("tab", { name: "Search" })).toHaveAttribute(
      "aria-selected",
      "true",
    )
  })

  it("Keeps the other tabs when the first tab's request fails", async () => {
    allowConsoleErrors()
    const { resources } = setupApis()
    setMockResponse.get(
      expect.stringContaining(urls.learningResources.list()),
      {},
      { code: 500 },
    )
    const { queryClient } = renderWithProviders(
      <ResourceCarousel title="My Carousel" config={TWO_TABS} />,
    )

    await waitFor(() =>
      expect(
        jest
          .mocked(makeRequest)
          .mock.calls.some(([args]) =>
            args.url.includes(urls.learningResources.list()),
          ),
      ).toBe(true),
    )
    await waitFor(() => expect(queryClient.isFetching()).toBe(0))
    fireEvent.click(screen.getByRole("tab", { name: "Search" }))
    await screen.findByText(resources.search.results[0].title)
  })

  it.each([
    { event: "hover", interact: (tab: HTMLElement) => user.hover(tab) },
    { event: "focus", interact: (tab: HTMLElement) => act(() => tab.focus()) },
  ])("Prefetches an unselected tab's data on $event", async ({ interact }) => {
    const { resources } = setupApis()
    renderWithProviders(
      <ResourceCarousel title="My Carousel" config={TWO_TABS} />,
    )

    await screen.findByText(resources.list.results[0].title)
    const tabs = screen.getAllByRole("tab")
    expect(searchRequested()).toBe(false)

    await interact(tabs[1])
    await waitFor(() => expect(searchRequested()).toBe(true))
    expect(tabs[0]).toHaveAttribute("aria-selected", "true")
  })

  it.each([{ isLoading: true }, { isLoading: false }])(
    "Hits the carousel endpoint iff not in loading state (isLoading=$isLoading)",
    async ({ isLoading }) => {
      const config: ResourceCarouselProps["config"] = [
        {
          label: "Search",
          size: "small",
          data: { type: "lr_search", params: { professional: true } },
        },
      ]

      renderWithProviders(
        <ResourceCarousel
          titleComponent="h1"
          title="My Carousel"
          config={config}
          isLoading={isLoading}
        />,
      )
      setupApis()
      await act(() => {
        // Goal here is just to flush the event queue; 0 timeout is good enough.
        return new Promise((resolve) => setTimeout(resolve, 0))
      })

      const carouselCall = expect.objectContaining({
        method: "get",
        url: expect.stringContaining(urls.search.resources()),
      })
      if (isLoading) {
        // Other requests (e.g. useUserMe from ResourceCard) may fire, but the
        // carousel endpoint specifically should not.
        expect(makeRequest).not.toHaveBeenCalledWith(carouselCall)
      } else {
        expect(makeRequest).toHaveBeenCalledWith(carouselCall)
      }
    },
  )

  it.each([
    { labels: ["First Tab", "Second Tab"], expectTabs: true },
    { labels: ["Irrelevant title"], expectTabs: false },
  ])(
    "Only renders tabs if multiple config items",
    async ({ labels, expectTabs }) => {
      const config: ResourceCarouselProps["config"] = labels.map((label) => {
        return {
          label,
          size: "small",
          data: { type: "lr_search", params: { q: label } },
        }
      })

      const { resources } = setupApis()

      renderWithProviders(
        <ResourceCarousel
          titleComponent="h1"
          title="My Carousel"
          config={config}
        />,
      )

      if (expectTabs) {
        const tabs = await screen.findAllByRole("tab")
        expect(tabs.map((tab) => tab.textContent)).toEqual(labels)
      } else {
        const tabs = screen.queryAllByRole("tab")
        expect(tabs).toHaveLength(0)
      }

      await screen.findByText(resources.search.results[1].title)
      await screen.findByText(resources.search.results[0].title)
      await screen.findByText(resources.search.results[2].title)
    },
  )

  it("calls API with expected parameters", async () => {
    const config: ResourceCarouselProps["config"] = [
      {
        label: "Resources",
        size: "small",
        data: {
          type: "resources",
          params: { resource_type: ["course", "program"], professional: true },
        },
      },
    ]
    setMockResponse.get(urls.userMe.get(), { is_authenticated: true })
    setupApis()
    renderWithProviders(
      <ResourceCarousel
        titleComponent="h1"
        title="My Carousel"
        config={config}
      />,
    )
    await waitFor(() => {
      expect(makeRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          method: "get",
          url: expect.stringContaining(urls.learningResources.list()),
        }),
      )
    })
    const call = makeRequest.mock.calls.find(([args]) => {
      return args.url.includes(urls.learningResources.list())
    })
    const url = call?.[0].url
    invariant(url)
    const urlParams = new URLSearchParams(url.split("?")[1])
    expect(urlParams.getAll("resource_type")).toEqual(["course", "program"])
    expect(urlParams.get("professional")).toEqual("true")
  })

  it.each([
    { titleComponent: "h1", expectedTag: "H1" },
    { titleComponent: "h3", expectedTag: "H3" },
  ] as const)(
    "Shows the correct title with correct heading level",
    async ({ titleComponent, expectedTag }) => {
      const config: ResourceCarouselProps["config"] = [
        {
          label: "Resources",
          size: "small",
          data: {
            type: "resources",
            params: {
              resource_type: ["course", "program"],
              professional: true,
            },
          },
        },
      ]
      setMockResponse.get(urls.userMe.get(), { is_authenticated: true })
      setupApis()
      renderWithProviders(
        <ResourceCarousel
          titleComponent={titleComponent}
          title="My Favorite Carousel"
          config={config}
        />,
      )

      const title = await screen.findByRole("heading", {
        name: "My Favorite Carousel",
      })
      expect(title.tagName).toBe(expectedTag)
    },
  )

  it("Excludes a resource if excludeResourceId is provided", async () => {
    const config: ResourceCarouselProps["config"] = [
      {
        label: "Resources",
        size: "small",
        data: {
          type: "resources",
          params: { resource_type: ["course", "program"], professional: true },
        },
      },
    ]
    const { resources } = setupApis()
    renderWithProviders(
      <ResourceCarousel
        titleComponent="h1"
        title="My Carousel"
        config={config}
        excludeResourceId={resources.list.results[1].id}
      />,
    )
    await screen.findByText(resources.list.results[0].title)
    await screen.findByText(resources.list.results[2].title)
    expect(screen.queryByText(resources.list.results[1].title)).toBeNull()
  })

  it("Does not render if all resources are excluded by excludeResourceId", async () => {
    const config: ResourceCarouselProps["config"] = [
      {
        label: "Resources",
        size: "small",
        data: {
          type: "resources",
          params: { resource_type: ["course", "program"], professional: true },
        },
      },
    ]
    const { resources } = setupApis({ count: 1 })
    const { view } = renderWithProviders(
      <ResourceCarousel
        titleComponent="h1"
        title="My Carousel"
        config={config}
        excludeResourceId={resources.list.results[0].id}
      />,
    )
    await waitFor(() => {
      expect(view.container.firstChild).toBeNull()
    })
  })

  it.each([
    { titleComponent: "h1", expectedLevel: 2 },
    { titleComponent: "h2", expectedLevel: 3 },
    { titleComponent: "h3", expectedLevel: 4 },
    { titleComponent: "h4", expectedLevel: 5 },
    { titleComponent: "h5", expectedLevel: 6 },
    { titleComponent: "h6", expectedLevel: 6 },
  ] as const)(
    "Resource cards have headingLevel set to next level down for screen reader navigation",
    async ({ titleComponent, expectedLevel }) => {
      const config: ResourceCarouselProps["config"] = [
        {
          label: "Resources",
          size: "small",
          data: {
            type: "resources",
            params: { resource_type: ["course"] },
          },
        },
      ]
      const { resources } = setupApis()
      renderWithProviders(
        <ResourceCarousel
          titleComponent={titleComponent}
          title="My Carousel"
          config={config}
        />,
      )

      await screen.findByRole("heading", {
        name: resources.list.results[0].title,
        level: expectedLevel,
      })
    },
  )

  test("clicking a card fires course_card_clicked with key payload fields", async () => {
    allowConsoleErrors()
    const config: ResourceCarouselProps["config"] = [
      {
        label: "Test Carousel",
        size: "small",
        data: {
          type: "resources",
          params: { resource_type: ["course"] },
        },
      },
    ]
    const { resources } = setupApis({ count: 2 })
    process.env.NEXT_PUBLIC_POSTHOG_API_KEY = "test-key"
    mockCapturePostHog.mockClear()

    renderWithProviders(
      <ResourceCarousel
        titleComponent="h2"
        title="Test Carousel"
        config={config}
      />,
    )

    const firstResource = resources.list.results[0]
    await user.click(
      await screen.findByRole("link", {
        name: new RegExp(firstResource.title),
      }),
    )

    expect(mockCapturePostHog).toHaveBeenCalledWith(
      PostHogEvents.CourseCardClicked,
      expect.objectContaining({
        label: "Test Carousel",
        resourceId: firstResource.id,
        readableId: firstResource.readable_id,
      }),
    )
    delete process.env.NEXT_PUBLIC_POSTHOG_API_KEY
  })

  describe("Skip link", () => {
    const skipConfig: ResourceCarouselProps["config"] = [
      {
        label: "Resources",
        size: "small",
        data: { type: "resources", params: { resource_type: ["course"] } },
      },
    ]

    it("renders a 'Skip {title}' link so keyboard users can bypass the cards", async () => {
      const { resources } = setupApis({ count: 4 })
      renderWithProviders(
        <ResourceCarousel
          titleComponent="h2"
          title="My Carousel"
          config={skipConfig}
        />,
      )
      // Wait for the carousel content to render.
      await screen.findByText(resources.list.results[0].title)

      expect(
        screen.getByRole("link", { name: "Skip My Carousel" }),
      ).toBeInTheDocument()
    })

    it("omits the skip link when there are too few cards to be worth skipping", async () => {
      const { resources } = setupApis({ count: 3 })
      renderWithProviders(
        <ResourceCarousel
          titleComponent="h2"
          title="My Carousel"
          config={skipConfig}
        />,
      )
      // Wait for the carousel content to render.
      await screen.findByText(resources.list.results[0].title)

      expect(
        screen.queryByRole("link", { name: "Skip My Carousel" }),
      ).not.toBeInTheDocument()
      expect(
        screen.queryByRole("link", { name: "Return to My Carousel" }),
      ).not.toBeInTheDocument()
    })

    it("moves focus past the carousel when the skip link is activated", async () => {
      const { resources } = setupApis({ count: 4 })
      renderWithProviders(
        <>
          <ResourceCarousel
            titleComponent="h2"
            title="My Carousel"
            config={skipConfig}
          />
          <a href="#after">After carousel</a>
        </>,
      )
      const firstCard = await screen.findByText(resources.list.results[0].title)

      const skip = screen.getByRole("link", { name: "Skip My Carousel" })
      await user.click(skip)

      // Activating the skip link lands focus on the carousel's own "Return to
      // {title}" link at the end of the block — a deterministic, named
      // destination — skipping every card.
      expect(
        screen.getByRole("link", { name: "Return to My Carousel" }),
      ).toHaveFocus()
      expect(firstCard.closest("a")).not.toHaveFocus()
    })
  })
})
