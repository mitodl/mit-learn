import React from "react"
import Image from "next/image"
import { Skeleton, styled } from "ol-components"
import { formatDurationClockTime } from "ol-utilities"
import type { VideoResource } from "api/v1"
import { videoDetailPath } from "@/common/urls"
import { stripAnchorTags } from "@/common/utils"
import * as Styled from "./VideoDetailPage.styled"
import { ListingShortCards } from "./ShortsGrid"
import { RiArrowRightLine } from "@remixicon/react"

type MoreFromPlaylistProps = {
  playlistId: number
  /** Display name of the playlist, used in headings and labels. */
  playlistLabel: string
  /** The playlist's own page, for the "see all" link. */
  playlistHref: string
  /** Sibling videos to list, already filtered and capped by the caller. */
  videos: VideoResource[]
  /**
   * Whether the playlist is a shorts playlist, decided by the caller from the
   * whole playlist rather than these few siblings.
   */
  shorts?: boolean
  /** Total videos in the playlist, used to decide whether to link to the rest. */
  totalVideos: number
  isLoading: boolean
}

/** How many shorts' cards show from the `sm` breakpoint up: one row of 4. */
const SHORTS_SHOWN_FROM_SM = 4

/** Phones show every card given (four rows of 2); wider screens the first 4. */
const ShortsMoreFromCards = styled(ListingShortCards)(({ theme }) => ({
  [theme.breakpoints.up("sm")]: {
    [`li:nth-of-type(n + ${SHORTS_SHOWN_FROM_SM + 1})`]: {
      display: "none",
    },
  },
}))

/** One row: thumbnail with duration badge and hover overlay, plus title/description. */
const MoreFromPlaylistItem: React.FC<{
  video: VideoResource
  playlistId: number
}> = ({ video, playlistId }) => {
  const duration = video.video?.duration
    ? formatDurationClockTime(video.video.duration)
    : null
  const imageUrl = video.image?.url ?? null
  const topicNames = (video.topics ?? [])
    .map((topic) => topic.name)
    .filter(Boolean)
    .join(" · ")

  return (
    <Styled.MoreFromItem
      href={videoDetailPath(video.id, playlistId, video.url_slug)}
      aria-label={`Open video ${video.title}`}
    >
      <Styled.ThumbnailWrapper>
        {imageUrl && (
          <Image
            src={imageUrl}
            alt={`Video thumbnail for ${video.title}. Duration: ${duration || "Unknown duration"}. Topics: ${topicNames || "No topics listed"}`}
            fill
            sizes="160px"
            style={{ objectFit: "cover" }}
          />
        )}
        {duration && (
          <Styled.DurationBadge $dense>{duration}</Styled.DurationBadge>
        )}
        <Styled.PlayOverlay className="play-overlay">
          <Styled.PlayIcon />
        </Styled.PlayOverlay>
      </Styled.ThumbnailWrapper>
      <Styled.MoreFromTextSide>
        <Styled.MoreFromItemTitle className="mf-title">
          {video.title}
        </Styled.MoreFromItemTitle>
        {video.description && (
          <Styled.MoreFromItemMeta
            component="div"
            /* Row is a link; anchors from the description would nest. */
            dangerouslySetInnerHTML={{
              __html: stripAnchorTags(video.description),
            }}
          />
        )}
      </Styled.MoreFromTextSide>
    </Styled.MoreFromItem>
  )
}

/**
 * "More from <playlist>" — the sibling-video list at the foot of the video detail
 * page. Renders nothing once loaded if the playlist has no other videos.
 */
const MoreFromPlaylist: React.FC<MoreFromPlaylistProps> = ({
  playlistId,
  playlistLabel,
  playlistHref,
  videos,
  shorts = false,
  totalVideos,
  isLoading,
}) => {
  if (isLoading) {
    return (
      <>
        <Skeleton
          variant="text"
          width={220}
          height={24}
          style={{ marginBottom: 8 }}
        />
        {Array.from({ length: 3 }).map((_, i) => (
          <Styled.MoreFromSkeletonRow key={i}>
            <Skeleton variant="rectangular" width={160} height={90} />
            <div style={{ flex: 1 }}>
              <Skeleton variant="text" width="70%" height={20} />
              <Skeleton variant="text" width="50%" height={16} />
            </div>
          </Styled.MoreFromSkeletonRow>
        ))}
      </>
    )
  }

  if (videos.length === 0) return null

  // +1 accounts for the video currently being watched, which is excluded from
  // `videos` — without it a fully-listed playlist would still offer "View all".
  const hasMore = totalVideos > videos.length + 1

  if (shorts) {
    // Counted against the fewest cards any screen shows, so no screen hides
    // a short without linking to it.
    const hasMoreShorts =
      totalVideos > Math.min(videos.length, SHORTS_SHOWN_FROM_SM) + 1
    // Its own wrapper draws the phone rule, so nothing draws it when there
    // are no other shorts (this returns null above).
    return (
      <Styled.ShortsMoreFrom>
        <Styled.ShortsMoreFromTitle component="h2">
          More from {playlistLabel}
        </Styled.ShortsMoreFromTitle>
        <ShortsMoreFromCards
          videos={videos}
          getHref={(video) =>
            videoDetailPath(video.id, playlistId, video.url_slug)
          }
        />
        {hasMoreShorts && (
          <Styled.ShortsSeeAllLink
            href={playlistHref}
            aria-label={`View all videos in ${playlistLabel}`}
          >
            View all in {playlistLabel}
            <RiArrowRightLine aria-hidden />
          </Styled.ShortsSeeAllLink>
        )}
      </Styled.ShortsMoreFrom>
    )
  }

  return (
    <>
      {/* A heading, so the cards aren't listed under "About this video". */}
      <Styled.MoreFromTitle component="h2">
        More from {playlistLabel}
      </Styled.MoreFromTitle>
      <Styled.MoreFromList>
        {videos.map((video) => (
          <React.Fragment key={video.id}>
            <MoreFromPlaylistItem video={video} playlistId={playlistId} />
            <Styled.SpacerBlock className="spacer-block" />
          </React.Fragment>
        ))}
      </Styled.MoreFromList>
      {hasMore && (
        <Styled.SeeAllLink
          href={playlistHref}
          aria-label={`View all videos in ${playlistLabel}`}
        >
          View all in {playlistLabel} →
        </Styled.SeeAllLink>
      )}
    </>
  )
}

export default MoreFromPlaylist
