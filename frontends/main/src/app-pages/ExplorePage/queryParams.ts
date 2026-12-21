import type {
  LearningResourcesApiLearningResourcesListRequest,
  PodcastEpisodesApiPodcastEpisodesListRequest,
  VideosApiVideosListRequest,
} from "api"

/**
 * Query params for the Explore page, shared with the route so the server
 * prefetches exactly the queries the sections read. Kept out of the "use
 * client" section files: a server component importing a value from one gets a
 * client reference, not the value.
 *
 * There is one query per resource type, and each section takes its own slice
 * of the results, so nothing appears twice on the page. Watch always uses
 * these; Featured, Listen and Read fall back to them where their featured
 * list slot has nothing to show (see featuredLists and useExploreResources).
 */

/** The featured row's video, then Watch's four. */
export const VIDEO_SLICES = { featured: [0, 1], watch: [1, 5] } as const

/**
 * More than the five shown: the newest videos are mostly shorts, which the
 * page leaves out (the home page shows them on their own), and the API can't
 * filter them by category.
 */
export const VIDEOS_PARAMS: VideosApiVideosListRequest = {
  limit: 20,
  sortby: "new",
}

/**
 * The featured row's three episodes, then Listen's featured episode and its
 * five "More episodes".
 */
export const EPISODE_SLICES = {
  featured: [0, 3],
  listenFeature: [3, 4],
  more: [4, 9],
} as const

export const PODCAST_EPISODES_PARAMS: PodcastEpisodesApiPodcastEpisodesListRequest =
  {
    limit: EPISODE_SLICES.more[1],
    sortby: "new",
  }

/**
 * The featured row's reading, then Read's three large cards and its row of
 * four. Readings are documents: lecture notes, textbooks, case studies and
 * the like.
 */
export const DOCUMENT_SLICES = {
  featured: [0, 1],
  readTop: [1, 4],
  readBottom: [4, 8],
} as const

export const DOCUMENTS_PARAMS: LearningResourcesApiLearningResourcesListRequest =
  {
    resource_type: ["document"],
    limit: DOCUMENT_SLICES.readBottom[1],
    sortby: "new",
  }
