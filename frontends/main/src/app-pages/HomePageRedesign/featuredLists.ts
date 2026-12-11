import type { QueryClient } from "@tanstack/react-query"
import type { FeaturedList } from "api"
import { featuredListsQueries } from "api/hooks/featuredLists"
import { learningResourceQueries } from "api/hooks/learningResources"

/** Each pathway card features two items. */
export const ITEM_COUNT = 2

/**
 * The featured list slots behind the Explore, Learn and Earn cards. Editors
 * choose each slot's learning path in the Django admin.
 */
export const PATHWAY_SLUGS = {
  explore: "explore",
  learn: "learn",
  earn: "earn",
} as const

export const PATHWAY_LISTS_PARAMS = { slug: Object.values(PATHWAY_SLUGS) }

/**
 * The ids behind every card's items, for one request: the first few of each
 * slot's items, sorted so the query (and its cache key) doesn't depend on slot
 * order. Empty when no slot has items, so nothing is fetched. At most three
 * cards of ITEM_COUNT, which fits the list endpoint's default page of 10.
 */
export const pathwayResourceIds = (lists: FeaturedList[]): number[] =>
  [
    ...new Set(lists.flatMap((list) => list.resource_ids.slice(0, ITEM_COUNT))),
  ].sort((a, b) => a - b)

/**
 * Server prefetch of the cards' two queries, so they render with their items.
 * Best-effort: a failure leaves the browser to fetch them.
 */
export const prefetchPathwayCards = async (queryClient: QueryClient) => {
  try {
    const lists = await queryClient.fetchQuery(
      featuredListsQueries.list(PATHWAY_LISTS_PARAMS),
    )
    const ids = pathwayResourceIds(lists.results)
    if (ids.length) {
      // The query useLearningResourcesBulkList(ids) runs.
      await queryClient.prefetchQuery(
        learningResourceQueries.list({ resource_id: ids }),
      )
    }
  } catch {
    // The cards fetch for themselves.
  }
}
