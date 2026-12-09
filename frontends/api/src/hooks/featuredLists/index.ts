import { useQuery } from "@tanstack/react-query"
import type { FeaturedListsApiFeaturedListsListRequest } from "@mitodl/mit-learn-api-axios/v1"
import { featuredListsQueries } from "./queries"

const useFeaturedLists = (
  params: FeaturedListsApiFeaturedListsListRequest,
  opts?: { enabled?: boolean },
) => {
  return useQuery({
    ...featuredListsQueries.list(params),
    ...opts,
  })
}

export { useFeaturedLists, featuredListsQueries }
