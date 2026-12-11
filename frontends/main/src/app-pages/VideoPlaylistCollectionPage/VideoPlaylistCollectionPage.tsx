"use client"

import React from "react"
import { styled, Skeleton, Typography } from "ol-components"
import { Button } from "@mitodl/smoot-design"
import { notFound } from "next/navigation"
import { useQuery } from "@tanstack/react-query"
import {
  learningResourceQueries,
  videoPlaylistQueries,
  useInfiniteLearningResourceItems,
} from "api/hooks/learningResources"
import { formatDurationHuman } from "ol-utilities"
import { isOcwPlaylist } from "@/common/utils"
import { videoDetailPath } from "@/common/urls"
import type { VideoResource, VideoPlaylistResource } from "api/v1"
import { ResourceTypeEnum, VideoResourceResourceTypeEnum } from "api/v1"
import { EpisodeItem } from "./SeriesVideoList"
import VideoPageHeader from "./VideoPageHeader"
import FeaturedVideo from "./FeaturedVideo"
import VideoCollection from "./VideoCollection"
import RelatedPlaylist from "./RelatedPlaylist"
import VideoContainer from "./VideoContainer"
import OcwLicense from "./OcwLicense"
import ShortsGrid, { isShortsList } from "./ShortsGrid"
import FeaturedShorts, { FEATURED_SHORTS_COUNT } from "./FeaturedShorts"
import { VIDEO_PLAYLIST_PAGE_SIZE } from "@/common/constants"

const Page = styled.div<{ $shorts?: boolean }>(({ theme, $shorts }) => ({
  backgroundColor: theme.custom.colors.lightGray1,
  minHeight: "100vh",
  ...($shorts && {
    // White, so its gray featured panel stands out.
    backgroundColor: theme.custom.colors.white,
    // It ends with its grid (and "Load more"), not related playlists, so it
    // needs its own space above the footer.
    paddingBottom: "80px",
    [theme.breakpoints.down("sm")]: {
      paddingBottom: "40px",
    },
  }),
}))

const EpisodeListSection = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.lightGray1,
}))

const EpisodeListContainer = styled(VideoContainer)(({ theme }) => ({
  [theme.breakpoints.up("sm")]: {
    padding: "0 48px !important",
  },
}))
const EpisodeListUl = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
})

const ShowMoreContainer = styled("div")(({ theme }) => ({
  width: "100%",
  display: "flex",
  justifyContent: "center",
  // The page's 16px gutter, which the full-width phone button would lack.
  [theme.breakpoints.down("sm")]: {
    boxSizing: "border-box",
    padding: "0 16px",
  },
}))

const ShowMoreButton = styled(Button, {
  shouldForwardProp: (prop) => prop !== "$shorts",
})<{ $shorts?: boolean }>(({ theme, $shorts }) => ({
  minWidth: "140px",
  margin: "40px 0 0px 0",
  // Shorts playlists: the "bordered" button, 48px tall with dark red text.
  ...($shorts && {
    // 64px below the grid.
    marginTop: "64px",
    height: "48px",
    padding: "0 32px",
    borderWidth: "1px",
    color: theme.custom.colors.darkRed,
    "&:hover:not(:disabled)": {
      color: theme.custom.colors.darkRed,
    },
  }),
  [theme.breakpoints.down("sm")]: {
    width: "100%",
    ...($shorts && { marginTop: "40px" }),
  },
}))

type VideoPlaylistCollectionPageProps = {
  playlistId: number
}

const VideoPlaylistCollectionPage: React.FC<
  VideoPlaylistCollectionPageProps
> = ({ playlistId }) => {
  const getVideoHref = (resource: VideoResource) =>
    videoDetailPath(resource.id, playlistId, resource.url_slug)

  const {
    data: playlist,
    isLoading: playlistLoading,
    isError,
  } = useQuery(videoPlaylistQueries.detail(playlistId))

  const {
    data: itemsData,
    isLoading: itemsLoading,
    isFetchingNextPage,
    hasNextPage,
    fetchNextPage,
  } = useInfiniteLearningResourceItems(playlistId, {
    learning_resource_id: playlistId,
    limit: VIDEO_PLAYLIST_PAGE_SIZE,
  })

  const isLoading = playlistLoading || itemsLoading
  const totalCount = itemsData?.pages[0]?.count ?? 0
  const videos = (
    itemsData?.pages.flatMap((page) =>
      page.results.map((rel) => rel.resource),
    ) ?? []
  ).filter(
    (item): item is VideoResource =>
      item.resource_type === VideoResourceResourceTypeEnum.Video,
  )
  const playlistType = isOcwPlaylist(playlist)
  // Decided from the first page only, so the layout doesn't switch when "Load
  // more" brings in later videos. The video detail page uses the same page.
  const firstPageIds = new Set(
    itemsData?.pages[0]?.results.map((rel) => rel.resource.id),
  )
  const firstPageVideos = videos.filter((video) => firstPageIds.has(video.id))
  const isShortsPlaylist = !playlistType && isShortsList(firstPageVideos)

  // A shorts playlist doesn't show related playlists, so they're only fetched
  // once the playlist and its first page show it isn't one.
  // Pending, not loading: a query waiting to be enabled still shows skeletons.
  const { data: similarData, isPending: similarLoading } = useQuery({
    ...learningResourceQueries.vectorSimilar({
      id: playlistId,
      limit: 6,
      resource_type: [ResourceTypeEnum.VideoPlaylist],
    }),
    enabled: !isLoading && !isShortsPlaylist,
  })

  if (isError) {
    return notFound()
  }

  const totalVideoSeconds = videos.reduce((acc, video) => {
    const duration = video.video?.duration ?? ""
    const match = /PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/.exec(duration)
    if (!match) return acc
    return (
      acc +
      parseInt(match[1] ?? "0") * 3600 +
      parseInt(match[2] ?? "0") * 60 +
      parseInt(match[3] ?? "0")
    )
  }, 0)
  const totalTime = formatDurationHuman(
    `PT${Math.floor(totalVideoSeconds / 3600)}H${Math.floor((totalVideoSeconds % 3600) / 60)}M${totalVideoSeconds % 60}S`,
  )

  const otherCollections = ((similarData ?? []) as VideoPlaylistResource[])
    .filter((resource) => resource.id !== playlistId)
    .slice(0, 6)
  return (
    <Page $shorts={isShortsPlaylist}>
      <VideoPageHeader
        playlist={playlist}
        isSeries={playlistType}
        isShorts={isShortsPlaylist}
        totalVideos={totalCount}
      />

      {isLoading ? (
        <Skeleton variant="rectangular" width="100%" height={460} />
      ) : isShortsPlaylist ? (
        <>
          <FeaturedShorts videos={videos} getHref={getVideoHref} />
          {videos.length > FEATURED_SHORTS_COUNT && (
            <ShortsGrid
              videos={videos.slice(FEATURED_SHORTS_COUNT)}
              getHref={getVideoHref}
            />
          )}
        </>
      ) : videos.length > 0 ? (
        <FeaturedVideo
          video={videos[0]}
          href={getVideoHref(videos[0])}
          isSeries={playlistType}
          totalVideos={totalCount}
          totalTime={totalTime}
        />
      ) : null}
      {!playlistType && !isShortsPlaylist && (
        <VideoCollection
          videos={videos.slice(1)} // 0th video is featured prominently
          isLoading={isLoading}
          getHref={getVideoHref}
        />
      )}
      {playlistType && (
        <EpisodeListSection>
          <EpisodeListContainer>
            <EpisodeListUl>
              {videos.map((video, i) => (
                <EpisodeItem
                  key={video.id}
                  episode={video}
                  href={getVideoHref(video)}
                  index={i + 1}
                />
              ))}
            </EpisodeListUl>
          </EpisodeListContainer>
        </EpisodeListSection>
      )}
      {hasNextPage && (
        <ShowMoreContainer>
          <ShowMoreButton
            variant={isShortsPlaylist ? "bordered" : "secondary"}
            size={isShortsPlaylist ? "large" : "medium"}
            $shorts={isShortsPlaylist}
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
          >
            {isFetchingNextPage ? "Loading..." : "Load more videos"}
          </ShowMoreButton>
        </ShowMoreContainer>
      )}
      {!itemsLoading && videos.length === 0 && (
        <Typography variant="body1" color="text.secondary">
          No videos found.
        </Typography>
      )}
      {!isLoading && playlistType && (
        <VideoContainer>
          <OcwLicense
            scope="course"
            license={playlist?.video_playlist?.license}
          />
        </VideoContainer>
      )}
      {!isShortsPlaylist && (
        <RelatedPlaylist
          collections={otherCollections}
          isLoading={similarLoading}
        />
      )}
    </Page>
  )
}

export default VideoPlaylistCollectionPage
