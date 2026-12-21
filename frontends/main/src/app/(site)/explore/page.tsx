import React from "react"
import type { Metadata } from "next"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import {
  learningResourceQueries,
  podcastEpisodeQueries,
  videoQueries,
} from "api/hooks/learningResources"
import type { AppPageProps } from "@/common/searchParams"
import { FeatureFlags, flagFallback } from "@/common/feature_flags"
import { getServerFlags } from "@/common/serverFeatureFlags"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import { getQueryClient } from "@/app/getQueryClient"
import ExplorePage from "@/app-pages/ExplorePage/ExplorePage"
import {
  DOCUMENTS_PARAMS,
  PODCAST_EPISODES_PARAMS,
  VIDEOS_PARAMS,
} from "@/app-pages/ExplorePage/queryParams"
import { prefetchExploreLists } from "@/app-pages/ExplorePage/featuredLists"
import { prefetchDrawerResource } from "@/page-components/LearningResourceDrawer/prefetchDrawerResource"
import ExploreFlagGate from "./ExploreFlagGate"

/**
 * getMetadataAsync rather than standardizeMetadata: the cards open the
 * resource drawer, so a `?resource=` variant of this page needs its own
 * metadata.
 */
export async function generateMetadata({
  searchParams,
}: AppPageProps<"/explore">): Promise<Metadata> {
  return safeGenerateMetadata(async () => {
    return await getMetadataAsync({
      title: "Explore",
      description:
        "Explore MIT teaching and research through videos, readings, podcasts, and more.",
      searchParams,
    })
  })
}

const Page: React.FC<AppPageProps<"/explore">> = async ({ searchParams }) => {
  const queryClient = getQueryClient()
  /**
   * The same value the gate renders with first. Off, the page is not found,
   * so there is nothing to prefetch; a visitor PostHog puts in the rollout
   * anyway gets the page, which fetches for itself.
   */
  const enabled = flagFallback(
    FeatureFlags.ExplorePageRedesign,
    await getServerFlags(),
  )

  if (enabled) {
    await Promise.all([
      prefetchDrawerResource(queryClient, searchParams),
      // The curated sections; the three lists below are their fallbacks, and
      // Watch.
      prefetchExploreLists(queryClient),
      queryClient.prefetchQuery(videoQueries.list(VIDEOS_PARAMS)),
      queryClient.prefetchQuery(
        podcastEpisodeQueries.list(PODCAST_EPISODES_PARAMS),
      ),
      queryClient.prefetchQuery(learningResourceQueries.list(DOCUMENTS_PARAMS)),
    ])
  }

  return (
    <ExploreFlagGate>
      <HydrationBoundary state={dehydrate(queryClient)}>
        <ExplorePage />
      </HydrationBoundary>
    </ExploreFlagGate>
  )
}

export default Page
