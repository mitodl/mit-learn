import type {
  AppPageProps,
  RegisteredSearchParams,
} from "@/common/searchParams"
import React from "react"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import {
  learningResourceQueries,
  offerorQueries,
} from "api/hooks/learningResources"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import SearchPage from "@/app-pages/SearchPage/SearchPage"
import {
  defaultFacetNames,
  getExtraFacetNames,
} from "@/app-pages/SearchPage/searchRequests"
import getSearchParams from "@/page-components/SearchDisplay/getSearchParams"
import {
  getVectorScoreTuning,
  toUnfacetedVectorSearchParams,
  toVectorSearchParams,
} from "@/page-components/SearchDisplay/vectorSearchParams"
import validateRequestParams from "@/page-components/SearchDisplay/validateRequestParams"
import { LearningResourcesSearchApiLearningResourcesSearchRetrieveRequest as LRSearchRequest } from "api"
import { getQueryClient } from "@/app/getQueryClient"
import { isHybridSearchEnabled } from "@/common/hybridSearch"
import { getServerFlags } from "@/common/serverFeatureFlags"
import { prefetchDrawerResource } from "@/page-components/LearningResourceDrawer/prefetchDrawerResource"

export async function generateMetadata({
  searchParams,
}: AppPageProps<"/search">) {
  return safeGenerateMetadata(async () => {
    return getMetadataAsync({
      title: "Search",
      searchParams,
    })
  })
}

const Page: React.FC<AppPageProps<"/search">> = async ({ searchParams }) => {
  const search = await searchParams

  // RegisteredSearchParams keeps named reads on this copy within the
  // cache-key whitelist; a bare URLSearchParams would accept any name.
  const urlParams: RegisteredSearchParams = new URLSearchParams(
    Object.entries(search).flatMap(([key, value]) =>
      Array.isArray(value)
        ? value.map((v) => [key, v])
        : [[key, String(value)]],
    ),
  )

  const params = getSearchParams({
    requestParams: validateRequestParams(search),
    constantSearchParams: {},
    facetNames: [
      ...(defaultFacetNames ?? []),
      ...(getExtraFacetNames(urlParams) ?? []),
    ] as typeof defaultFacetNames,
    page: Number(search.page ?? 1),
  })

  const queryClient = getQueryClient()
  // The server's flag values feed the client hook during the server render, so
  // this prefetch resolves `disable-hybrid-search` from the same values to
  // match the endpoint the server render and hydration query.
  const isHybridSearch = isHybridSearchEnabled(
    urlParams,
    await getServerFlags(),
  )
  const hasSearchTerm = typeof params.q === "string" && params.q.trim() !== ""

  const prefetchSearch = () => {
    if (!isHybridSearch) {
      return queryClient.prefetchQuery(
        learningResourceQueries.search(params as LRSearchRequest),
      )
    }
    // The admin score tuning params are part of the request, so the prefetch
    // must include them or the client would refetch on hydration.
    const scoreTuning = getVectorScoreTuning(urlParams)
    return queryClient.prefetchQuery(
      learningResourceQueries.vectorSearch(
        hasSearchTerm
          ? toUnfacetedVectorSearchParams(params, {}, scoreTuning)
          : toVectorSearchParams(params, scoreTuning),
      ),
    )
  }

  await Promise.all([
    queryClient.prefetchQuery(offerorQueries.list({})),
    prefetchDrawerResource(queryClient, searchParams),
    prefetchSearch(),
  ])

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <SearchPage />
    </HydrationBoundary>
  )
}

export default Page
