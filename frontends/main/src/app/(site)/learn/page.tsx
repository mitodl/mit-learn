import React from "react"
import type { Metadata } from "next"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import type { AppPageProps } from "@/common/searchParams"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import { getQueryClient } from "@/app/getQueryClient"
import { prefetchDrawerResource } from "@/page-components/LearningResourceDrawer/prefetchDrawerResource"
import LearnPage from "@/app-pages/LearnPage/LearnPage"
import { FeatureFlags } from "@/common/feature_flags"
import FlagGate from "@/page-components/FlagGate/FlagGate"

export async function generateMetadata({
  searchParams,
}: AppPageProps<"/learn">): Promise<Metadata> {
  return safeGenerateMetadata(async () => {
    return await getMetadataAsync({
      title: "Free MIT courses",
      description:
        "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
      searchParams,
    })
  })
}

const Page: React.FC<AppPageProps<"/learn">> = async ({ searchParams }) => {
  const queryClient = getQueryClient()
  await prefetchDrawerResource(queryClient, searchParams)

  return (
    <FlagGate flag={FeatureFlags.HomePageRedesign}>
      <HydrationBoundary state={dehydrate(queryClient)}>
        <LearnPage />
      </HydrationBoundary>
    </FlagGate>
  )
}

export default Page
