import type { AppPageProps } from "@/common/searchParams"
import React from "react"
import type { Metadata } from "next"
import HomePageFlagGate from "@/app-pages/HomePage/HomePageFlagGate"
import { FEATURED_COMMON_PARAMS } from "@/app-pages/HomePage/carousels"
import { FeatureFlags, flagFallback } from "@/common/feature_flags"
import { getServerFlags } from "@/common/serverFeatureFlags"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import {
  learningResourceQueries,
  topicQueries,
} from "api/hooks/learningResources"
import { testimonialsQueries } from "api/hooks/testimonials"
import {
  NewsEventsListFeedTypeEnum,
  newsEventsQueries,
} from "api/hooks/newsEvents"
import { getQueryClient } from "@/app/getQueryClient"

export async function generateMetadata({
  searchParams,
}: AppPageProps<"/">): Promise<Metadata> {
  return safeGenerateMetadata(async () => {
    return await getMetadataAsync({
      title: "Learn with MIT",
      searchParams,
    })
  })
}

const Page: React.FC<AppPageProps<"/">> = async () => {
  const queryClient = getQueryClient()
  // The same value the page renders with first (see HomePageFlagGate).
  const redesign = flagFallback(
    FeatureFlags.HomePageRedesign,
    await getServerFlags(),
  )

  await Promise.all([
    // Featured Courses carousel "All", which the redesign doesn't have.
    !redesign &&
      queryClient.prefetchQuery(
        learningResourceQueries.featured({
          ...FEATURED_COMMON_PARAMS,
        }),
      ),
    // Browse by Topic
    queryClient.prefetchQuery(topicQueries.list({ is_toplevel: true })),

    queryClient.prefetchQuery(testimonialsQueries.list({ position: 1 })),
    queryClient.prefetchQuery(
      newsEventsQueries.list({
        feed_type: [NewsEventsListFeedTypeEnum.Events],
        limit: 5,
        sortby: "event_date",
      }),
    ),
    queryClient.prefetchQuery(
      newsEventsQueries.list({
        feed_type: [NewsEventsListFeedTypeEnum.News],
        limit: 6,
        sortby: "-news_date",
      }),
    ),
  ])

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <HomePageFlagGate heroImageIndex={Math.floor(Math.random() * 5) + 1} />
    </HydrationBoundary>
  )
}

export default Page
