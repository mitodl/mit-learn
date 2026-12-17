import React from "react"
import { makeRequest, setMockResponse, urls, factories } from "api/test-utils"
import { videoDetailPath } from "@/common/urls"
import { renderWithProviders, screen, user, within } from "@/test-utils"
import VideoPage from "./VideoPlaylistCollectionPage"
import { ResourceTypeEnum } from "api/v1"
import type { VideoResource } from "api/v1"
import {
  VIDEO_PLAYLIST_PAGE_SIZE as VIDEOS_PAGE_SIZE,
  VIDEO_SHORT_CATEGORY,
} from "@/common/constants"
import { formatDurationClockTime } from "ol-utilities"

jest.mock("next-nprogress-bar", () => ({
  useRouter: () => ({}),
}))

const makePlaylist = () =>
  factories.learningResources.videoPlaylist({
    title: "MIT Faculty Interviews",
    description: "Conversations with faculty on the future of technology.",
  })

const makeSeriesPlaylist = () =>
  factories.learningResources.videoPlaylist({
    title: "MIT Faculty Interviews",
    description: "Conversations with faculty on the future of technology.",
    offered_by: { code: "ocw", name: "OCW", channel_url: null },
  })

const makeVideo = (
  overrides: { title?: string; resource_category?: string } = {},
) =>
  factories.learningResources.resource({
    resource_type: ResourceTypeEnum.Video,
    ...overrides,
  })

const setupApis = ({
  playlistId,
  videos,
  playlist = makePlaylist(),
  similarCollections = [],
}: {
  playlistId: number
  videos: ReturnType<typeof makeVideo>[]
  playlist?: ReturnType<typeof makePlaylist>
  similarCollections?: ReturnType<typeof makePlaylist>[]
}) => {
  // Playlist detail endpoint: /api/v1/video_playlists/{id}/
  setMockResponse.get(
    expect.stringContaining(`/api/v1/video_playlists/${playlistId}/`),
    playlist,
  )

  // Items endpoint used by useInfiniteLearningResourceItems: includes ?limit=N
  const itemRelationships = videos.map((resource, i) => ({
    id: i + 1,
    child: resource.id,
    parent: playlistId,
    position: i + 1,
    resource,
  }))
  setMockResponse.get(
    `${urls.learningResources.items({ id: playlistId })}?limit=${VIDEOS_PAGE_SIZE}`,
    {
      count: videos.length,
      next: null,
      previous: null,
      results: itemRelationships,
    },
  )

  setMockResponse.get(
    expect.stringContaining(
      urls.learningResources.vectorSimilar({ id: playlistId }),
    ),
    similarCollections,
  )
}

describe("VideoPage", () => {
  describe("playlist header", () => {
    test("renders the playlist title once data is loaded", async () => {
      const playlist = makePlaylist()
      setupApis({ playlistId: playlist.id, videos: [], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("heading", { name: playlist.title })
    })

    test("renders the playlist description once data is loaded", async () => {
      const playlist = makePlaylist()
      setupApis({ playlistId: playlist.id, videos: [], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText(playlist.description!)
    })

    test("renders a rich-text playlist description as markup, not tags", async () => {
      // OVS descriptions are rich text now. The header used to interpolate the
      // value, so an author's formatting reached the learner as visible tags.
      const playlist = makePlaylist()
      playlist.description =
        "<p>A <strong>seminar</strong> series</p><ul><li>Start with " +
        '<a href="https://learn.mit.edu/x">session 3</a></li></ul>'
      setupApis({ playlistId: playlist.id, videos: [], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const emphasis = await screen.findByText("seminar")
      expect(emphasis.tagName).toBe("STRONG")
      expect(screen.getByRole("listitem")).toBeInTheDocument()
      expect(screen.getByRole("link", { name: "session 3" })).toHaveAttribute(
        "href",
        "https://learn.mit.edu/x",
      )
      expect(screen.queryByText(/<strong>/)).not.toBeInTheDocument()
    })
  })

  describe("featured video", () => {
    test("renders the first video as the featured video after loading", async () => {
      const playlist = makePlaylist()
      const featured = makeVideo({ title: "Featured Interview Title" })
      setupApis({ playlistId: playlist.id, videos: [featured], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findAllByText(featured.title)
    })

    test("does not render featured video section when there are no videos", async () => {
      const playlist = makePlaylist()
      setupApis({ playlistId: playlist.id, videos: [], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("heading", { name: playlist.title })
      // With no videos the featured video grid should be absent
      expect(screen.queryByRole("img")).not.toBeInTheDocument()
    })
  })

  describe("collection videos", () => {
    test("renders collection videos (all except first) after loading", async () => {
      const playlist = makePlaylist()
      const [first, second, third] = [
        makeVideo({ title: "Video One" }),
        makeVideo({ title: "Video Two" }),
        makeVideo({ title: "Video Three" }),
      ]
      setupApis({
        playlistId: playlist.id,
        videos: [first, second, third],
        playlist,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText(second.title)
      await screen.findByText(third.title)
    })

    test("collection contains all videos except the featured one", async () => {
      const playlist = makePlaylist()
      const [featured, collection1, collection2] = [
        makeVideo({ title: "Featured Video" }),
        makeVideo({ title: "Collection Video A" }),
        makeVideo({ title: "Collection Video B" }),
      ]
      setupApis({
        playlistId: playlist.id,
        videos: [featured, collection1, collection2],
        playlist,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      // Wait for data to load
      await screen.findByText(collection1.title)

      // Collection should contain Collection Video A and B, but featured
      // appears only in the featured section (desktop-title + mobile-title spans), not in the collection list
      const allFeatured = screen.getAllByText(featured.title)
      expect(allFeatured).toHaveLength(2)
    })
  })

  describe("other collections", () => {
    test("renders other collections from similar resources", async () => {
      const playlist = makePlaylist()
      const similarCollections = [
        factories.learningResources.videoPlaylist({
          title: "MIT Research Highlights",
          resource_category: "Collection",
          video_playlist: {
            video_count: 22,
            channel: {
              channel_id: "101",
              title: "MIT Open Learning",
            },
          },
          duration: "PT8H24M",
        }),
      ]

      setupApis({
        playlistId: playlist.id,
        videos: [makeVideo({ title: "Featured Video" })],
        playlist,
        similarCollections,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText("Other Collections")
      await screen.findByText("MIT Research Highlights")
      await screen.findByText("22 videos · 8h 24m")
    })
  })

  describe("video navigation", () => {
    test("navigates to the detail page when a collection video is clicked", async () => {
      const playlist = makePlaylist()
      const [featured, collection] = [
        makeVideo({ title: "Featured Video" }),
        makeVideo({ title: "Collection Video" }),
      ]
      setupApis({
        playlistId: playlist.id,
        videos: [featured, collection],
        playlist,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const titleEl = await screen.findByText(collection.title)
      expect(titleEl.closest("a")).toHaveAttribute(
        "href",
        videoDetailPath(collection.id, playlist.id, collection.url_slug),
      )
    })

    test("navigates to the detail page when the featured video is clicked", async () => {
      const playlist = makePlaylist()
      const featured = makeVideo({ title: "Quantum Computing and the Future" })
      setupApis({
        playlistId: playlist.id,
        videos: [featured],
        playlist,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const titleEls = await screen.findAllByText(featured.title)
      expect(titleEls[0].closest("a")).toHaveAttribute(
        "href",
        videoDetailPath(featured.id, playlist.id, featured.url_slug),
      )
    })
  })

  describe("shorts playlist", () => {
    const makeShort = (title: string) =>
      makeVideo({ title, resource_category: VIDEO_SHORT_CATEGORY })

    const makeShorts = (count: number) =>
      Array.from({ length: count }, (_, i) => makeShort(`Short ${i + 1}`))

    test("features the newest short, lists the next four, and grids the rest", async () => {
      const playlist = makePlaylist()
      const shorts = makeShorts(7)
      const [pick, ...others] = shorts
      setupApis({ playlistId: playlist.id, videos: shorts, playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const hrefOf = (short: (typeof shorts)[number]) =>
        videoDetailPath(short.id, playlist.id, short.url_slug)
      const featured = await screen.findByRole("region", { name: pick.title })
      expect(within(featured).queryByText("Editor’s pick")).toBeNull()
      expect(
        within(featured).getByRole("heading", { level: 2, name: pick.title }),
      ).toBeInTheDocument()
      expect(
        within(featured).getByRole("link", { name: `Play ${pick.title}` }),
      ).toHaveAttribute("href", hrefOf(pick))

      // Listed twice, as rows and (on phones, which hide the rows) as cards.
      const [rows, phoneCards] = within(featured).getAllByRole("list")
      for (const list of [rows, phoneCards]) {
        const listed = within(list).getAllByRole("link")
        expect(listed.map((link) => link.getAttribute("href"))).toEqual(
          others.slice(0, 4).map(hrefOf),
        )
      }

      const grid = screen.getByRole("region", { name: "Videos" })
      const cards = within(grid).getAllByRole("listitem")
      expect(cards).toHaveLength(2)
      others.slice(4).forEach((short, i) => {
        // Named by its title, then its duration.
        expect(
          within(cards[i]).getByRole("link", {
            name: `${short.title} (${formatDurationClockTime((short as VideoResource).video!.duration!)})`,
          }),
        ).toHaveAttribute("href", hrefOf(short))
      })
    })

    test("has no grid when every short is featured", async () => {
      const playlist = makePlaylist()
      const shorts = makeShorts(2)
      setupApis({ playlistId: playlist.id, videos: shorts, playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("region", { name: shorts[0].title })
      expect(
        screen.queryByRole("region", { name: "Videos" }),
      ).not.toBeInTheDocument()
    })

    test("ends with the grid, without other collections", async () => {
      const playlist = makePlaylist()
      setupApis({
        playlistId: playlist.id,
        videos: makeShorts(6),
        playlist,
        similarCollections: [
          factories.learningResources.videoPlaylist({
            title: "MIT Research Highlights",
          }),
        ],
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("region", { name: "Videos" })
      expect(screen.queryByText("Other Collections")).not.toBeInTheDocument()
      // Nor are they fetched.
      expect(
        makeRequest.mock.calls.some(([args]) =>
          args.url.startsWith(
            urls.learningResources.vectorSimilar({ id: playlist.id }),
          ),
        ),
      ).toBe(false)
    })

    test("loads the pick's thumbnail eagerly and first, and the rest lazily", async () => {
      const playlist = makePlaylist()
      const shorts = makeShorts(7)
      setupApis({ playlistId: playlist.id, videos: shorts, playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const featured = await screen.findByRole("region", {
        name: shorts[0].title,
      })
      const grid = screen.getByRole("region", { name: "Videos" })
      const images = [
        ...featured.querySelectorAll("img"),
        ...grid.querySelectorAll("img"),
      ]
      // The pick, then the four rows and their phone cards (each hidden at
      // the other sizes, so lazy keeps the hidden ones from loading) and the
      // grid's two.
      expect(images.map((img) => img.getAttribute("loading"))).toEqual([
        "eager",
        ...Array(10).fill("lazy"),
      ])
      expect(images.map((img) => img.getAttribute("fetchpriority"))).toEqual([
        "high",
        ...Array(10).fill(null),
      ])
    })

    test("a playlist mixing shorts and regular videos keeps the regular layout", async () => {
      const playlist = makePlaylist()
      const featured = makeVideo({ title: "Featured Video" })
      setupApis({
        playlistId: playlist.id,
        videos: [featured, makeShort("A Short")],
        playlist,
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText("A Short")
      // desktop-title + mobile-title spans of the featured video
      expect(screen.getAllByText(featured.title)).toHaveLength(2)
      expect(
        screen.queryByRole("region", { name: "Videos" }),
      ).not.toBeInTheDocument()
    })

    test("keeps the grid when 'Load more' brings in a regular video", async () => {
      const playlist = makePlaylist()
      const firstPage = Array.from({ length: VIDEOS_PAGE_SIZE }, (_, i) =>
        makeShort(`Short ${i + 1}`),
      )
      const regular = makeVideo({ title: "Regular Video" })
      const itemsUrl = urls.learningResources.items({ id: playlist.id })
      const nextUrl = `${itemsUrl}?limit=${VIDEOS_PAGE_SIZE}&offset=${VIDEOS_PAGE_SIZE}`
      const relationship = (
        resource: ReturnType<typeof makeVideo>,
        position: number,
      ) => ({
        id: position,
        child: resource.id,
        parent: playlist.id,
        position,
        resource,
      })
      setupApis({ playlistId: playlist.id, videos: [], playlist })
      setMockResponse.get(`${itemsUrl}?limit=${VIDEOS_PAGE_SIZE}`, {
        count: VIDEOS_PAGE_SIZE + 1,
        next: nextUrl,
        previous: null,
        results: firstPage.map((short, i) => relationship(short, i + 1)),
      })
      setMockResponse.get(nextUrl, {
        count: VIDEOS_PAGE_SIZE + 1,
        next: null,
        previous: null,
        results: [relationship(regular, VIDEOS_PAGE_SIZE + 1)],
      })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const grid = await screen.findByRole("region", { name: "Videos" })
      await user.click(screen.getByRole("button", { name: /Load more videos/ }))
      await within(grid).findByText(regular.title)
      // All but the five featured above it.
      expect(within(grid).getAllByRole("listitem")).toHaveLength(
        VIDEOS_PAGE_SIZE + 1 - 5,
      )
    })
  })

  describe("series playlist", () => {
    test("renders 'Video Series' label in the header for an OCW playlist", async () => {
      const playlist = makeSeriesPlaylist()
      setupApis({ playlistId: playlist.id, videos: [], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText("Video Series")
    })

    test("renders all videos as episodes instead of the collection grid", async () => {
      const playlist = makeSeriesPlaylist()
      const [ep1, ep2, ep3] = [
        makeVideo({ title: "Episode One" }),
        makeVideo({ title: "Episode Two" }),
        makeVideo({ title: "Episode Three" }),
      ]
      setupApis({ playlistId: playlist.id, videos: [ep1, ep2, ep3], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByText(ep1.title)
      await screen.findByText(ep2.title)
      await screen.findByText(ep3.title)
    })

    test("does not render the collection grid for a series playlist", async () => {
      const playlist = makeSeriesPlaylist()
      const [ep1, ep2] = [
        makeVideo({ title: "Episode One" }),
        makeVideo({ title: "Episode Two" }),
      ]
      setupApis({ playlistId: playlist.id, videos: [ep1, ep2], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      // Wait for data
      await screen.findByText(ep1.title)

      // The collection grid uses a role="list" of video cards; the episode
      // list does not re-use that component, so "All Videos" heading should
      // be absent
      expect(screen.queryByText("All Videos")).not.toBeInTheDocument()
    })

    test("renders 'Start watching' button on the featured video for a series", async () => {
      const playlist = makeSeriesPlaylist()
      const featured = makeVideo({ title: "Series Opener" })
      setupApis({ playlistId: playlist.id, videos: [featured], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("link", { name: /start watching/i })
    })

    test("each episode row links to the correct video detail URL", async () => {
      const playlist = makeSeriesPlaylist()
      const [ep1, ep2] = [
        makeVideo({ title: "Episode Alpha" }),
        makeVideo({ title: "Episode Beta" }),
      ]
      setupApis({ playlistId: playlist.id, videos: [ep1, ep2], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      // Episode titles are rendered as text inside EpisodeRowLink anchors
      const ep1Title = await screen.findByText(ep1.title)
      expect(ep1Title.closest("a")).toHaveAttribute(
        "href",
        videoDetailPath(ep1.id, playlist.id, ep1.url_slug),
      )

      const ep2Title = screen.getByText(ep2.title)
      expect(ep2Title.closest("a")).toHaveAttribute(
        "href",
        videoDetailPath(ep2.id, playlist.id, ep2.url_slug),
      )
    })
  })

  describe("Creative Commons license", () => {
    test("shows the series license", async () => {
      const series = makeSeriesPlaylist()
      const playlist = {
        ...series,
        video_playlist: {
          ...series.video_playlist!,
          license: "https://creativecommons.org/licenses/by-nc/4.0/",
        },
      }
      const episode = makeVideo({ title: "Episode One" })
      setupApis({ playlistId: playlist.id, videos: [episode], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      const link = await screen.findByRole("link", {
        name: "Attribution-NonCommercial 4.0 International",
      })
      expect(link).toHaveAttribute(
        "href",
        "https://creativecommons.org/licenses/by-nc/4.0/",
      )
      screen.getByText(
        /^The content of this course is licensed under the Creative Commons/,
      )
    })

    test("shows no license on a playlist that is not an OCW series", async () => {
      const nonSeries = makePlaylist()
      const playlist = {
        ...nonSeries,
        video_playlist: {
          ...nonSeries.video_playlist!,
          license: "https://creativecommons.org/licenses/by-nc/4.0/",
        },
      }
      const episode = makeVideo({ title: "Episode One" })
      setupApis({ playlistId: playlist.id, videos: [episode], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("heading", { name: playlist.title })
      await screen.findAllByText(episode.title)
      expect(screen.queryByText(/is licensed under/)).not.toBeInTheDocument()
    })

    test("shows no license on a series without one", async () => {
      const playlist = makeSeriesPlaylist()
      const episode = makeVideo({ title: "Episode One" })
      setupApis({ playlistId: playlist.id, videos: [episode], playlist })

      renderWithProviders(<VideoPage playlistId={playlist.id} />)

      await screen.findByRole("heading", { name: playlist.title })
      await screen.findAllByText(episode.title)
      expect(screen.queryByText(/is licensed under/)).not.toBeInTheDocument()
    })
  })
})
