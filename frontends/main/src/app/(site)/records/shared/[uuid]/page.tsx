import React from "react"
import type { Metadata } from "next"
import type { AppPageProps } from "@/common/searchParams"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import { recordsQueries } from "api/mitxonline-hooks/records"
import { getQueryClient } from "@/app/getQueryClient"
import { standardizeMetadata } from "@/common/metadata"
import { SharedRecordPage } from "@/app-pages/RecordsPage/SharedRecordPage"

export const metadata: Metadata = standardizeMetadata({
  title: "Program Record",
  robots: { index: false },
})

const Page: React.FC<AppPageProps<"/records/shared/[uuid]">> = async ({
  params,
}) => {
  const { uuid } = await params
  const queryClient = getQueryClient()
  // A missing or revoked link 404s here so the page is served with a 404.
  await queryClient.fetchQueryOr404(recordsQueries.sharedLearnerRecord(uuid))
  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <SharedRecordPage uuid={uuid} />
    </HydrationBoundary>
  )
}

export default Page
