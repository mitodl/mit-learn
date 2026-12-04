import type { QueryClient } from "@tanstack/react-query"
import { learningResourceQueries } from "api/hooks/learningResources"
import { drawerResourceId } from "@/common/urls"
import type { ServerSearchParams } from "@/common/searchParams"

/**
 * Prefetch the resource a `?resource=` URL opens in the drawer, so the drawer
 * renders its details on first paint instead of a skeleton that the details
 * then push around.
 *
 * Call it on the server, before `dehydrate`, in every page whose metadata
 * passes `searchParams` to `getMetadataAsync`. That metadata fetches the same
 * query, so the prefetch adds no API request, and it 404s the page for an
 * unknown id. A missing or malformed id prefetches nothing.
 *
 * `RoutedDrawer` opens in an effect, so in development `usePrefetchWarnings`
 * lists this query as "prefetched but not accessed during initial render".
 * The drawer reads it once it opens.
 */
const prefetchDrawerResource = async (
  queryClient: QueryClient,
  searchParams: Promise<ServerSearchParams>,
) => {
  const id = drawerResourceId(await searchParams)
  if (id) {
    await queryClient.prefetchQuery(learningResourceQueries.detail(id))
  }
}

export { prefetchDrawerResource }
