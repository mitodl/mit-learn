import React from "react"
import { factories } from "api/test-utils"
import { renderWithProviders, screen } from "@/test-utils"
import VideoEmbedPage from "./VideoEmbedPage"
import type { VideoResource } from "api/v1"
import { ResourceTypeEnum } from "api/v1"

jest.mock("next-nprogress-bar", () => ({
  useRouter: () => ({}),
}))

jest.mock("@/page-components/VideoPlayer/VideoJsPlayer", () => ({
  __esModule: true,
  default: (props: { sources?: { src: string; type: string }[] }) => (
    <div
      data-testid="video-js-player"
      data-sources={JSON.stringify(props.sources ?? [])}
    />
  ),
}))

const makeVideo = (overrides: Partial<VideoResource> = {}): VideoResource =>
  factories.learningResources.video({
    resource_type: ResourceTypeEnum.Video,
    video: {
      id: 1,
      streaming_url: "https://example.com/video.m3u8",
      duration: "PT10M",
      caption_urls: [],
      cover_image_url: null,
    },
    ...overrides,
  }) as VideoResource

describe("VideoEmbedPage", () => {
  test("renders VideoJsPlayer for a video with a streaming URL", async () => {
    const video = makeVideo()

    renderWithProviders(<VideoEmbedPage videoResource={video} />)

    const player = await screen.findByTestId("video-js-player")
    expect(player).toBeInTheDocument()

    const sources = JSON.parse(player.getAttribute("data-sources") ?? "[]")
    expect(sources[0].type).toBe("application/x-mpegURL")
  })

  test("renders VideoJsPlayer with mp4 source type", async () => {
    const video = makeVideo({
      video: {
        id: 2,
        streaming_url: "https://example.com/video.mp4",
        duration: "PT5M",
        caption_urls: [],
        cover_image_url: null,
        license: null,
      },
    })

    renderWithProviders(<VideoEmbedPage videoResource={video} />)

    const player = await screen.findByTestId("video-js-player")
    const sources = JSON.parse(player.getAttribute("data-sources") ?? "[]")
    expect(sources[0].type).toBe("video/mp4")
  })

  test("renders YouTube iframe for a video with content_files youtube_id", async () => {
    const video = makeVideo({
      video: {
        id: 3,
        streaming_url: null,
        duration: "PT3M",
        caption_urls: [],
        cover_image_url: null,
        license: null,
      },
      content_files: [
        factories.learningResources.contentFile({ youtube_id: "dQw4w9WgXcQ" }),
      ],
    })

    renderWithProviders(<VideoEmbedPage videoResource={video} />)

    const iframe = await screen.findByTitle(/^Video: /)
    expect(iframe).toHaveAttribute(
      "src",
      expect.stringContaining("dQw4w9WgXcQ"),
    )
  })
})
