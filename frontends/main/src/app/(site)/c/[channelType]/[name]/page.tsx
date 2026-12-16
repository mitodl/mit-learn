import type {
  AppPageProps,
  RegisteredSearchParams,
} from "@/common/searchParams"
import React from "react"
import ChannelPage from "@/app-pages/ChannelPage/ChannelPage"
import { ChannelTypeEnum } from "api/v0"
import {
  FeaturedListOfferedByEnum,
  LearningResourcesSearchApiLearningResourcesSearchRetrieveRequest as LRSearchRequest,
  PaginatedLearningResourceOfferorDetailList,
  LearningResourceOfferorDetail,
} from "api"
import { getMetadataAsync, safeGenerateMetadata } from "@/common/metadata"
import { HydrationBoundary, dehydrate } from "@tanstack/react-query"
import {
  learningResourceQueries,
  offerorQueries,
} from "api/hooks/learningResources"
import { channelQueries } from "api/hooks/channels"
import {
  asRedesignedChannelType,
  featuredParams,
} from "@/app-pages/ChannelPage/topicFeatured"
import { testimonialsQueries } from "api/hooks/testimonials"
import getSearchParams from "@/page-components/SearchDisplay/getSearchParams"
import {
  TOPIC_TABS,
  findActiveTab,
} from "@/page-components/SearchDisplay/tabConfigs"
import validateRequestParams from "@/page-components/SearchDisplay/validateRequestParams"
import {
  getConstantSearchParams,
  getFacets,
} from "@/app-pages/ChannelPage/searchRequests"
import { isInEnum } from "@/common/utils"
import { notFound } from "next/navigation"
import { getQueryClient } from "@/app/getQueryClient"
import { isHybridSearchEnabled } from "@/common/hybridSearch"
import { getServerFlags } from "@/common/serverFeatureFlags"
import { prefetchDrawerResource } from "@/page-components/LearningResourceDrawer/prefetchDrawerResource"
import {
  getVectorScoreTuning,
  toUnfacetedVectorSearchParams,
  toVectorSearchParams,
} from "@/page-components/SearchDisplay/vectorSearchParams"

export async function generateMetadata({
  searchParams,
  params,
}: AppPageProps<"/c/[channelType]/[name]">) {
  const { channelType, name } = await params

  return safeGenerateMetadata(async () => {
    const queryClient = getQueryClient()

    const data = await queryClient.fetchQuery(
      channelQueries.detailByType(channelType, name),
    )

    return getMetadataAsync({
      searchParams,
      title: data.title,
      description: data.public_description,
    })
  })
}

const Page: React.FC<AppPageProps<"/c/[channelType]/[name]">> = async ({
  params,
  searchParams,
}) => {
  const { name, channelType } = await params
  if (!isInEnum(channelType, ChannelTypeEnum)) {
    notFound()
  }

  const search = await searchParams

  const queryClient = getQueryClient()
  /* Which of the redesigned pages this is, if it is one of them -- the
     Featured row and the tabs' default both turn on the answer. */
  const redesignedChannelType = asRedesignedChannelType(channelType)

  const channel = await queryClient.fetchQueryOr404(
    channelQueries.detailByType(channelType, name),
  )

  await Promise.all([
    queryClient.prefetchQuery(offerorQueries.list({})),
    prefetchDrawerResource(queryClient, searchParams),
    channelType === ChannelTypeEnum.Unit &&
      queryClient.prefetchQuery(
        learningResourceQueries.featured({
          limit: 12,
          offered_by: [name as FeaturedListOfferedByEnum],
        }),
      ),
    channelType === ChannelTypeEnum.Unit &&
      queryClient.prefetchQuery(testimonialsQueries.list({ offerors: [name] })),
    /**
     * The redesigned hero is drawn differently with no Featured row to carry,
     * so the answer has to be in hand for the first paint: without it the hero
     * renders as though there were a row, then reframes when the row turns out
     * not to exist.
     */
    redesignedChannelType &&
      queryClient.prefetchQuery(
        channelQueries.featured(featuredParams(redesignedChannelType, name)),
      ),
  ])

  const offerors =
    queryClient
      .getQueryData<PaginatedLearningResourceOfferorDetailList>(
        offerorQueries.list({}).queryKey,
      )
      ?.results.reduce(
        (memo, offeror) => ({
          ...memo,
          [offeror.code]: offeror,
        }),
        [],
      ) ?? {}

  const constantSearchParams = getConstantSearchParams(channel.search_filter)

  // RegisteredSearchParams keeps named reads on this copy within the
  // cache-key whitelist; a bare URLSearchParams would accept any name.
  const urlParams: RegisteredSearchParams = new URLSearchParams(
    Object.entries(search).flatMap(([key, value]) =>
      Array.isArray(value)
        ? value.map((v) => [key, v])
        : [[key, String(value)]],
    ),
  )

  const { facetNames } = getFacets(
    channelType,
    offerors as unknown as Record<string, LearningResourceOfferorDetail>,
    constantSearchParams,
    null,
    urlParams,
  )

  const requestParams: Parameters<typeof getSearchParams>[0]["requestParams"] =
    validateRequestParams(search)
  /**
   * A redesigned page opens on courses and programs, so a bare URL to one
   * searches for those where every other page searches everything. This has
   * to be the request the default tab makes, or the client discards what was
   * prefetched and asks again.
   */
  const resourceTypeGroups =
    redesignedChannelType && !search.resource_type_group
      ? findActiveTab(TOPIC_TABS, []).resource_type_groups
      : undefined
  const searchRequest = getSearchParams({
    requestParams,
    constantSearchParams,
    resourceTypeGroups,
    facetNames,
    page: Number(search.page ?? 1),
  })

  // The server's flag values feed the client hook during the server render, so
  // this prefetch resolves `disable-hybrid-search` from the same values to
  // match the endpoint the server render and hydration query.
  const isHybridSearch = isHybridSearchEnabled(
    urlParams,
    await getServerFlags(),
  )
  // The admin score tuning params are part of the request, so the prefetch
  // must include them or the client would refetch on hydration.
  const scoreTuning = getVectorScoreTuning(urlParams)

  const prefetchSearch = (request: typeof searchRequest) => {
    const hasSearchTerm =
      typeof request.q === "string" && request.q.trim() !== ""
    if (isHybridSearch) {
      return queryClient.prefetchQuery(
        learningResourceQueries.vectorSearch(
          hasSearchTerm
            ? toUnfacetedVectorSearchParams(
                request,
                constantSearchParams,
                scoreTuning,
              )
            : toVectorSearchParams(request, scoreTuning),
        ),
      )
    }
    return queryClient.prefetchQuery(
      learningResourceQueries.search(request as LRSearchRequest),
    )
  }

  await prefetchSearch(searchRequest)

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <ChannelPage />
    </HydrationBoundary>
  )
}

export default Page
