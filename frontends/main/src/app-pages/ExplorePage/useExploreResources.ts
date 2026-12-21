import { useMemo } from "react"
import { useQuery } from "@tanstack/react-query"
import { ResourceTypeEnum } from "api"
import type { LearningResource } from "api"
import { featuredListsQueries } from "api/hooks/featuredLists"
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
import {
  EXPLORE_LISTS_PARAMS,
  EXPLORE_SLUGS,
  MAX_ITEMS_PER_SLOT,
  exploreResourceIds,
  exploreResourcesQuery,
} from "./featuredLists"

type Slice = readonly [start: number, end: number]

const take = <T>(items: T[] | undefined, [start, end]: Slice): T[] =>
  items?.slice(start, end) ?? []

const size = ([start, end]: Slice) => end - start

const ofType = (items: LearningResource[], type: ResourceTypeEnum) =>
  items.filter((item) => item.resource_type === type)

/**
 * The items of each Explore slot, in the slot's order: the resources of the
 * learning path an editor chose for it.
 */
const useCuratedItems = () => {
  const lists = useQuery(featuredListsQueries.list(EXPLORE_LISTS_PARAMS))
  const ids = useMemo(
    () => exploreResourceIds(lists.data?.results ?? []),
    [lists.data],
  )
  const resources = useQuery({
    ...exploreResourcesQuery(ids),
    enabled: ids.length > 0,
  })
  const items = useMemo(() => {
    const byId = new Map(
      resources.data?.results.map((resource) => [resource.id, resource]),
    )
    const slot = (slug: string): LearningResource[] =>
      (
        lists.data?.results.find((list) => list.slug === slug)?.resource_ids ??
        []
      )
        .slice(0, MAX_ITEMS_PER_SLOT)
        .map((id) => byId.get(id))
        .filter((resource) => resource !== undefined)
    return {
      featured: slot(EXPLORE_SLUGS.featured),
      listen: slot(EXPLORE_SLUGS.listen),
      read: slot(EXPLORE_SLUGS.read),
    }
  }, [lists.data, resources.data])
  return {
    ...items,
    // A failed request counts as an empty slot, so its section falls back.
    isLoading: lists.isLoading || (ids.length > 0 && resources.isLoading),
  }
}

/**
 * The page's resources, each section's share already picked out.
 *
 * Featured, Listen and Read show their slot's items, keeping only the types
 * each place shows. Where a slot has nothing to show, because it has no path
 * or no item of the right type, the place shows the newest resources instead,
 * sliced as before so the fallback sections don't repeat each other. Featured
 * falls back part by part: its video, its reading and its episodes. Watch
 * always shows the newest videos, skipping the one Featured shows.
 *
 * Each section's loading flag covers its slot until the slot is known not to
 * be filled, so a curated section never flashes its fallback.
 */
const useExploreResources = () => {
  const curated = useCuratedItems()
  const videos = useQuery(videoQueries.list(VIDEOS_PARAMS))
  const episodes = useQuery(podcastEpisodeQueries.list(PODCAST_EPISODES_PARAMS))
  const documents = useQuery(learningResourceQueries.list(DOCUMENTS_PARAMS))
  // Lectures and demonstrations; shorts have a place of their own.
  const v = videos.data?.results.filter(
    (video) => video.resource_category !== VIDEO_SHORT_CATEGORY,
  )
  const e = episodes.data?.results
  const d = documents.data?.results

  const featuredVideo = ofType(curated.featured, ResourceTypeEnum.Video)[0]
  const featuredReading = ofType(curated.featured, ResourceTypeEnum.Document)[0]
  const featuredEpisodes = take(
    ofType(curated.featured, ResourceTypeEnum.PodcastEpisode),
    [0, size(EPISODE_SLICES.featured)],
  )
  const listenEpisodes = ofType(curated.listen, ResourceTypeEnum.PodcastEpisode)
  const readDocuments = ofType(curated.read, ResourceTypeEnum.Document)

  /** Loading until the slot is in, then until its fallback is, if it needs one. */
  const loading = (hasCurated: boolean, fallbackLoading: boolean) =>
    curated.isLoading || (!hasCurated && fallbackLoading)

  const listenMore = size(EPISODE_SLICES.more)
  const readTop = size(DOCUMENT_SLICES.readTop)
  const readBottom = size(DOCUMENT_SLICES.readBottom)

  return {
    featured: {
      video: featuredVideo ?? take(v, VIDEO_SLICES.featured)[0],
      reading: featuredReading ?? take(d, DOCUMENT_SLICES.featured)[0],
      episodes: featuredEpisodes.length
        ? featuredEpisodes
        : take(e, EPISODE_SLICES.featured),
      videoLoading: loading(!!featuredVideo, videos.isLoading),
      readingLoading: loading(!!featuredReading, documents.isLoading),
      episodesLoading: loading(featuredEpisodes.length > 0, episodes.isLoading),
    },
    /**
     * The newest videos after the featured one. With a curated featured
     * video, the newest isn't in Featured, so Watch starts with it, leaving
     * out the curated one if it is among them.
     */
    watch: featuredVideo
      ? take(
          v?.filter((video) => video.id !== featuredVideo.id),
          [0, size(VIDEO_SLICES.watch)],
        )
      : take(v, VIDEO_SLICES.watch),
    // Which videos Watch starts at depends on the slot.
    watchLoading: curated.isLoading || videos.isLoading,
    listen: listenEpisodes.length
      ? {
          feature: listenEpisodes[0],
          more: take(listenEpisodes, [1, 1 + listenMore]),
        }
      : {
          feature: take(e, EPISODE_SLICES.listenFeature)[0],
          more: take(e, EPISODE_SLICES.more),
        },
    listenLoading: loading(listenEpisodes.length > 0, episodes.isLoading),
    read: readDocuments.length
      ? {
          top: take(readDocuments, [0, readTop]),
          bottom: take(readDocuments, [readTop, readTop + readBottom]),
        }
      : {
          top: take(d, DOCUMENT_SLICES.readTop),
          bottom: take(d, DOCUMENT_SLICES.readBottom),
        },
    readLoading: loading(readDocuments.length > 0, documents.isLoading),
  }
}

export default useExploreResources
