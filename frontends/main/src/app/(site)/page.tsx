import type { AppPageProps } from "@/common/searchParams"
import React from "react"
import type { Metadata } from "next"
import HomePage from "@/app-pages/HomePage/HomePage"
import { FEATURED_COMMON_PARAMS } from "@/app-pages/HomePage/carousels"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import {
  learningResourceQueries,
  topicQueries,
} from "api/hooks/learningResources"
import { testimonialsQueries } from "api/hooks/testimonials"
import { newsEventsQueries } from "api/hooks/newsEvents"
import {
  EVENTS_PARAMS,
  NEWS_PARAMS,
  TESTIMONIALS_PARAMS,
  TOP_LEVEL_TOPICS_PARAMS,
} from "@/app-pages/HomePage/queryParams"
import { getQueryClient } from "@/app/getQueryClient"
import { prefetchDrawerResource } from "@/page-components/LearningResourceDrawer/prefetchDrawerResource"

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

const Page: React.FC<AppPageProps<"/">> = async ({ searchParams }) => {
  const queryClient = getQueryClient()

  await Promise.all([
    prefetchDrawerResource(queryClient, searchParams),
    // Featured Courses carousel "All"
    queryClient.prefetchQuery(
      learningResourceQueries.featured({
        ...FEATURED_COMMON_PARAMS,
      }),
    ),
    // Browse by Topic
    queryClient.prefetchQuery(topicQueries.list(TOP_LEVEL_TOPICS_PARAMS)),

    queryClient.prefetchQuery(testimonialsQueries.list(TESTIMONIALS_PARAMS)),
    queryClient.prefetchQuery(newsEventsQueries.list(EVENTS_PARAMS)),
    queryClient.prefetchQuery(newsEventsQueries.list(NEWS_PARAMS)),
  ])

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <HomePage heroImageIndex={Math.floor(Math.random() * 5) + 1} />
    </HydrationBoundary>
  )
}

export default Page
