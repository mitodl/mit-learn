import { queryOptions } from "@tanstack/react-query"
import { featuredListsApi } from "../../clients"
import type { FeaturedListsApiFeaturedListsListRequest as FeaturedListsListRequest } from "@mitodl/mit-learn-api-axios/v1"

const featuredListKeys = {
  root: ["featured_lists"],
  listRoot: () => [...featuredListKeys.root, "list"],
  list: (params: FeaturedListsListRequest) => [
    ...featuredListKeys.listRoot(),
    params,
  ],
}

/**
 * Featured list slots: named places on pages, such as the home page's Learn
 * card, each showing the items of the learning path an editor chose for it.
 */
const featuredListsQueries = {
  list: (params: FeaturedListsListRequest) =>
    queryOptions({
      queryKey: featuredListKeys.list(params),
      queryFn: () =>
        featuredListsApi.featuredListsList(params).then((res) => res.data),
    }),
}

export { featuredListsQueries, featuredListKeys }
