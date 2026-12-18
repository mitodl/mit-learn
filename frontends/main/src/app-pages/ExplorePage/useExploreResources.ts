import { useQuery } from "@tanstack/react-query"
import type { LearningResource } from "api"
import {
  learningResourceQueries,
  podcastEpisodeQueries,
  videoQueries,
} from "api/hooks/learningResources"
import { VIDEO_SHORT_CATEGORY } from "@/common/constants"
import {
  DOCUMENTS_PARAMS,
  DOCUMENT_SLICES,
  EPISODE_SLICES,
  PODCAST_EPISODES_PARAMS,
  VIDEOS_PARAMS,
  VIDEO_SLICES,
} from "./queryParams"

type Slice = readonly [start: number, end: number]

const take = <T extends LearningResource>(
  items: T[] | undefined,
  [start, end]: Slice,
): T[] => items?.slice(start, end) ?? []

/**
 * The page's videos, podcast episodes and readings, each section's share
 * already sliced off. The route prefetches all three queries.
 */
const useExploreResources = () => {
  const videos = useQuery(videoQueries.list(VIDEOS_PARAMS))
  const episodes = useQuery(podcastEpisodeQueries.list(PODCAST_EPISODES_PARAMS))
  const documents = useQuery(learningResourceQueries.list(DOCUMENTS_PARAMS))
  // Lectures and demonstrations; shorts have a place of their own.
  const v = videos.data?.results.filter(
    (video) => video.resource_category !== VIDEO_SHORT_CATEGORY,
  )
  const e = episodes.data?.results
  const d = documents.data?.results
  return {
    videosLoading: videos.isLoading,
    episodesLoading: episodes.isLoading,
    documentsLoading: documents.isLoading,
    featured: {
      video: take(v, VIDEO_SLICES.featured)[0],
      reading: take(d, DOCUMENT_SLICES.featured)[0],
      episodes: take(e, EPISODE_SLICES.featured),
    },
    watch: take(v, VIDEO_SLICES.watch),
    listen: {
      feature: take(e, EPISODE_SLICES.listenFeature)[0],
      more: take(e, EPISODE_SLICES.more),
    },
    read: {
      top: take(d, DOCUMENT_SLICES.readTop),
      bottom: take(d, DOCUMENT_SLICES.readBottom),
    },
  }
}

export default useExploreResources
