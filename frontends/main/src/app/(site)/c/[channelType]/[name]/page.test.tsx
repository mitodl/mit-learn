import { factories, makeRequest, setMockResponse, urls } from "api/test-utils"
import { ChannelTypeEnum } from "api/v0"
import Page from "./page"
import { getServerFlags } from "@/common/serverFeatureFlags"
import { FeatureFlags } from "@/common/feature_flags"

jest.mock("@/common/serverFeatureFlags", () => ({ getServerFlags: jest.fn() }))
const mockGetServerFlags = jest.mocked(getServerFlags)

jest.mock("@/app/getQueryClient", () => {
  const { makeBrowserQueryClient } = jest.requireActual("@/app/getQueryClient")
  return { getQueryClient: () => makeBrowserQueryClient({ maxRetries: 0 }) }
})

const SEARCH_RESPONSE = {
  count: 0,
  next: null,
  previous: null,
  results: [],
  metadata: {
    aggregations: {},
    suggestions: [],
  },
}

const setupChannel = (channelType: ChannelTypeEnum = ChannelTypeEnum.Topic) => {
  const channel = factories.channels.channel({
    channel_type: channelType,
    search_filter: "topic=Economics",
  })
  setMockResponse.get(
    urls.channels.details(channel.channel_type, channel.name),
    channel,
  )
  setMockResponse.get(
    urls.offerors.list(),
    factories.learningResources.offerors({ count: 0 }),
  )
  setMockResponse.get(expect.stringContaining(urls.search.resources()), {
    ...SEARCH_RESPONSE,
  })
  setMockResponse.get(expect.stringContaining(urls.search.vectorResources()), {
    ...SEARCH_RESPONSE,
  })
  /* A topic page prefetches its Featured row, the hero being drawn
     differently where there is none to carry. */
  setMockResponse.get(
    expect.stringContaining(
      urls.channels.featured(channel.channel_type, channel.name),
    ),
    { count: 0, next: null, previous: null, results: [] },
  )
  return channel
}

const calledWith = (base: string) =>
  makeRequest.mock.calls.some(([args]) => args.url.startsWith(base))

beforeEach(() => {
  mockGetServerFlags.mockResolvedValue({})
})

afterEach(() => {
  delete process.env.NEXT_PUBLIC_DISABLE_HYBRID_SEARCH
})

test("prefetches vector results by default", async () => {
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ q: "test" }),
  })

  expect(calledWith(urls.search.vectorResources())).toBe(true)
  expect(calledWith(urls.search.resources())).toBe(false)
})

test("keeps the channel's constant search params in the vector prefetch", async () => {
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ q: "test" }),
  })

  const vectorCall = makeRequest.mock.calls.find(([args]) =>
    args.url.startsWith(urls.search.vectorResources()),
  )
  const searchParams = new URL(vectorCall?.[0].url ?? "").searchParams
  expect(searchParams.get("hybrid_search")).toBe("true")
  expect(searchParams.get("q")).toBe("test")
  // The channel's own filter must survive; user-selected facets are applied
  // client-side for text queries.
  expect(searchParams.get("topic")).toBe("Economics")
})

test("prefetches OpenSearch results when vector_search is disabled", async () => {
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ q: "test", vector_search: "false" }),
  })

  expect(calledWith(urls.search.resources())).toBe(true)
  expect(calledWith(urls.search.vectorResources())).toBe(false)
})

test("prefetches OpenSearch results when the env kill switch is set", async () => {
  process.env.NEXT_PUBLIC_DISABLE_HYBRID_SEARCH = "true"
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ q: "test" }),
  })

  expect(calledWith(urls.search.resources())).toBe(true)
  expect(calledWith(urls.search.vectorResources())).toBe(false)
})

test("prefetches OpenSearch results when the server's disable-hybrid-search flag is on", async () => {
  mockGetServerFlags.mockResolvedValue({
    [FeatureFlags.DisableHybridSearch]: true,
  })
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ q: "test" }),
  })

  expect(calledWith(urls.search.resources())).toBe(true)
  expect(calledWith(urls.search.vectorResources())).toBe(false)
})

/** The resource_type_group values of each vector search prefetched. */
const prefetchedGroups = () =>
  makeRequest.mock.calls
    .filter(([args]) => args.url.startsWith(urls.search.vectorResources()))
    .map(([args]) =>
      new URL(args.url, "http://mit.edu").searchParams.getAll(
        "resource_type_group",
      ),
    )

test.each([ChannelTypeEnum.Topic, ChannelTypeEnum.Department])(
  "a bare %s URL prefetches only the courses and programs it opens on",
  async (channelType) => {
    const channel = setupChannel(channelType)

    await Page({
      params: Promise.resolve({
        channelType: channel.channel_type,
        name: channel.name,
      }),
      searchParams: Promise.resolve({}),
    })

    expect(prefetchedGroups()).toEqual([["course", "program"]])
  },
)

test("a topic URL naming its groups prefetches only those", async () => {
  const channel = setupChannel()

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({ resource_type_group: "learning_material" }),
  })

  expect(prefetchedGroups()).toEqual([["learning_material"]])
})

test("a department prefetches its own featured row", async () => {
  const channel = setupChannel(ChannelTypeEnum.Department)

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({}),
  })

  expect(
    calledWith(urls.channels.featured(channel.channel_type, channel.name)),
  ).toBe(true)
})

test("other channels prefetch only the unfiltered search", async () => {
  /* A pathway: the department has joined the redesign above, and a unit
     prefetches a featured row of its own. */
  const channel = setupChannel(ChannelTypeEnum.Pathway)

  await Page({
    params: Promise.resolve({
      channelType: channel.channel_type,
      name: channel.name,
    }),
    searchParams: Promise.resolve({}),
  })

  expect(prefetchedGroups()).toEqual([[]])
})
