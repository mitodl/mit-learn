import { queryOptions } from "@tanstack/react-query"
import type { BasketWithProduct } from "@mitodl/mitxonline-api-axios/v0"

import { basketsApi } from "../../clients"

const basketKeys = {
  root: ["mitxonline", "baskets"],
  current: () => [...basketKeys.root, "current"],
}

const basketQueries = {
  /**
   * The learner's basket, or null if they have none. MITx Online keeps one
   * basket per learner, so the list has at most one entry.
   */
  current: () =>
    queryOptions({
      queryKey: basketKeys.current(),
      queryFn: async (): Promise<BasketWithProduct | null> => {
        const response = await basketsApi.basketsList()
        return response.data[0] ?? null
      },
      staleTime: 0,
    }),
}

export { basketKeys, basketQueries }
